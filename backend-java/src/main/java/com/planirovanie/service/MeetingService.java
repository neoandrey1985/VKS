package com.planirovanie.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.planirovanie.entity.ConfRoom;
import com.planirovanie.repo.ConfRoomRepo;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;

/** Access tokens for in-app LiveKit rooms and folders of stored recordings. */
@Service
public class MeetingService {

    public static final Set<String> TEAM_RITUALS = Set.of("daily", "grooming", "demo", "retro");
    public static final Set<String> RITUALS = Set.of("daily", "grooming", "demo", "retro", "pi");

    private final ObjectMapper json = new ObjectMapper();
    private final String apiKey;
    private final String apiSecret;
    private final long ttlSeconds;
    private final Path recordingsDir;
    private final ConfRoomRepo confRooms;

    public MeetingService(
            @Value("${app.meetings.api-key:vks}") String apiKey,
            @Value("${app.meetings.api-secret:vks-livekit-dev-secret-32bytes!}") String apiSecret,
            @Value("${app.meetings.ttl-seconds:14400}") long ttlSeconds,
            @Value("${app.meetings.recordings-dir:data/recordings}") String recordingsDir,
            ConfRoomRepo confRooms) {
        this.apiKey = apiKey;
        this.apiSecret = apiSecret;
        this.ttlSeconds = ttlSeconds;
        this.recordingsDir = Path.of(recordingsDir).toAbsolutePath().normalize();
        this.confRooms = confRooms;
    }

    /** Guest link is closed when the instant room ended or the guest window passed. Missing room stays open. */
    public boolean guestLinkOpen(String roomId) {
        if (!customId(roomId) || confRooms == null) return true;
        return confRooms.findById(roomId).map(this::roomOpenForGuest).orElse(true);
    }

    private boolean roomOpenForGuest(ConfRoom row) {
        long now = System.currentTimeMillis();
        if (row.exp != null && row.exp > 0 && row.exp <= now) return false;
        Long until = guestUntil(row.extra);
        return until == null || until <= 0 || until > now;
    }

    private Long guestUntil(String extra) {
        if (extra == null || extra.isBlank()) return null;
        try {
            JsonNode n = json.readTree(extra).get("guestUntil");
            if (n == null || n.isNull() || !n.canConvertToLong()) return null;
            return n.asLong();
        } catch (Exception e) {
            return null;
        }
    }

    public static void checkRitual(String ritual) {
        if (ritual == null || !RITUALS.contains(ritual)) {
            throw new IllegalArgumentException("unknown ritual");
        }
    }

    /** User-created room id: `c` plus 4–24 lowercase letters or digits. */
    public static boolean customId(String id) {
        return id != null && id.matches("c[a-z0-9]{4,24}");
    }

    public static void checkRoomId(String id) {
        if (id != null && (RITUALS.contains(id) || customId(id))) return;
        throw new IllegalArgumentException("unknown room");
    }

    /** Room name is scoped so two teams (or two streams) never share a LiveKit room. */
    public static String roomName(boolean stream, String scopeId, String ritual) {
        checkRitual(ritual);
        if (stream != "pi".equals(ritual)) throw new IllegalArgumentException("unknown ritual");
        return (stream ? "s-" : "t-") + safeId(scopeId) + "-" + ritual;
    }

    /** A saved or instant room belongs to one team. */
    public static String customRoomName(String teamId, String roomId) {
        if (!customId(roomId)) throw new IllegalArgumentException("unknown room");
        return "t-" + safeId(teamId) + "-" + roomId;
    }

    public static String safeId(String id) {
        if (id == null) throw new IllegalArgumentException("scope");
        String safe = id.replaceAll("[^A-Za-z0-9_-]", "");
        if (safe.isEmpty() || safe.length() > 40) throw new IllegalArgumentException("scope");
        return safe;
    }

    public String token(String room, String identity, String displayName, boolean canPublish, boolean roomAdmin) {
        String who = (identity == null || identity.isBlank()) ? "user" : identity.trim();
        long now = System.currentTimeMillis() / 1000L;
        Map<String, Object> video = new LinkedHashMap<>();
        video.put("roomJoin", true);
        video.put("room", room);
        video.put("canPublish", canPublish);
        video.put("canSubscribe", true);
        video.put("canPublishData", true);
        video.put("roomAdmin", roomAdmin);
        Map<String, Object> claims = new LinkedHashMap<>();
        claims.put("iss", apiKey);
        claims.put("sub", who);
        claims.put("nbf", now - 10);
        claims.put("exp", now + ttlSeconds);
        if (displayName != null && !displayName.isBlank()) claims.put("name", displayName.trim());
        claims.put("video", video);
        return sign(claims);
    }

    public Path recordingsDir() {
        return recordingsDir;
    }

    public Path scopeDir(String scope) throws java.io.IOException {
        String safe = safeId(scope);
        Path dir = recordingsDir.resolve(safe).normalize();
        if (!dir.startsWith(recordingsDir)) throw new IllegalArgumentException("scope");
        Files.createDirectories(dir);
        return dir;
    }

    public static boolean recordingNameOk(String name) {
        if (name == null || !name.matches("[a-z0-9]+-s\\d+-\\d+\\.webm")) return false;
        int cut = name.indexOf("-s");
        if (cut <= 0) return false;
        String id = name.substring(0, cut);
        return RITUALS.contains(id) || customId(id);
    }

    /** Transcript and protocol sit next to the recording: `{room}-s{n}-{epoch}-{transcript|protocol}.txt`. */
    public static boolean noteNameOk(String name) {
        if (name == null || !name.matches("[a-z0-9]+-s\\d+-\\d+-(transcript|protocol)\\.txt")) return false;
        int cut = name.indexOf("-s");
        if (cut <= 0) return false;
        String id = name.substring(0, cut);
        return RITUALS.contains(id) || customId(id);
    }

    public static String ritualOfNote(String name) {
        if (!noteNameOk(name)) return null;
        return name.substring(0, name.indexOf("-s"));
    }

    public static String transcriptNameOf(String recording) {
        if (!recordingNameOk(recording)) return null;
        return recording.substring(0, recording.length() - 5) + "-transcript.txt";
    }

    public static String ritualOfRecording(String name) {
        if (!recordingNameOk(name)) return null;
        return name.substring(0, name.indexOf("-s"));
    }

    String sign(Map<String, Object> claims) {
        try {
            String header = b64("{\"alg\":\"HS256\",\"typ\":\"JWT\"}".getBytes(StandardCharsets.UTF_8));
            String payload = b64(json.writeValueAsBytes(claims));
            String input = header + "." + payload;
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(apiSecret.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            String sig = b64(mac.doFinal(input.getBytes(StandardCharsets.UTF_8)));
            return input + "." + sig;
        } catch (Exception e) {
            throw new IllegalStateException("meeting token", e);
        }
    }

    private static String b64(byte[] data) {
        return Base64.getUrlEncoder().withoutPadding().encodeToString(data);
    }
}
