package com.planirovanie.web;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.planirovanie.dto.Dtos.ConfRoomDto;
import com.planirovanie.entity.UserSession;
import com.planirovanie.service.MeetingService;
import com.planirovanie.service.ProtocolService;
import com.planirovanie.service.StateService;
import com.planirovanie.service.TranscriptService;
import com.planirovanie.service.VersionConflictException;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.stream.Stream;

/** In-app ritual rooms: a LiveKit token and a recording stored for the current team or its stream. */
@RestController
@RequestMapping("/api/meetings")
public class MeetingController {

    private final MeetingService meetings;
    private final TranscriptService transcripts;
    private final ProtocolService protocols;
    private final StateService state;
    private final ObjectMapper json = new ObjectMapper();

    public MeetingController(MeetingService meetings, TranscriptService transcripts, ProtocolService protocols,
                             StateService state) {
        this.meetings = meetings;
        this.transcripts = transcripts;
        this.protocols = protocols;
        this.state = state;
    }

    /** Any signed-in user saves only the rooms they created. */
    @PutMapping("/rooms")
    public ResponseEntity<?> saveRooms(@RequestBody JsonNode body) {
        try {
            List<ConfRoomDto> rooms = new ArrayList<>();
            if (body != null && body.has("rooms") && body.get("rooms").isArray()) {
                for (JsonNode node : body.get("rooms")) {
                    if (node != null && node.isObject()) rooms.add(json.convertValue(node, ConfRoomDto.class));
                }
            }
            Long base = null;
            if (body != null && body.has("baseVersion") && body.get("baseVersion").isNumber()) {
                base = body.get("baseVersion").asLong();
            }
            long version = state.replaceOwnRooms(rooms, base);
            return ResponseEntity.ok(Map.of("version", version));
        } catch (VersionConflictException ex) {
            return ResponseEntity.status(HttpStatus.CONFLICT).body(Map.of(
                    "error", "version_conflict",
                    "version", ex.currentVersion,
                    "rooms", state.ownRooms()));
        }
    }

    @GetMapping("/token")
    public Map<String, Object> token(@RequestParam(required = false) String ritual,
                                     @RequestParam(required = false) String room,
                                     @RequestParam(defaultValue = "1") String publish,
                                     @RequestParam(defaultValue = "0") String host,
                                     @RequestParam(required = false) String name,
                                     HttpServletRequest req) {
        UserSession session = session(req);
        String teamId = attr(req, "team");
        String streamId = attr(req, "teamStreamId");
        String custom = MeetingService.customId(room) ? room : (MeetingService.customId(ritual) ? ritual : null);
        boolean stream = custom == null && "pi".equals(ritual);
        String role = roleOf(req, stream ? "streamRole" : "teamRole");
        boolean guest = session == null;
        boolean held = "0".equals(publish);
        boolean editorish = "EDITOR".equals(role) || "ADMIN".equals(role);
        // A signed-in viewer stays an observer. A guest may publish until the host holds them.
        boolean canPublish = !held && (guest || editorish);
        boolean wantHost = "1".equals(host) || "true".equalsIgnoreCase(host);
        boolean admin = "ADMIN".equals(role) || (wantHost && editorish);
        String display = cleanName(name);
        String identity;
        if (!guest && session.username != null && !session.username.isBlank()) {
            identity = session.username;
            if (display.isBlank()) display = identity;
        } else {
            String slug = display.isBlank() ? "guest" : slug(display);
            identity = "guest-" + slug + "-" + UUID.randomUUID().toString().replace("-", "").substring(0, 8);
            if (display.isBlank()) display = "Гость";
        }
        if (guest && custom != null && !meetings.guestLinkOpen(custom)) {
            throw new ResponseStatusException(HttpStatus.GONE, "guest_link_expired");
        }
        String live;
        try {
            live = custom != null
                    ? MeetingService.customRoomName(teamId, custom)
                    : MeetingService.roomName(stream, stream ? streamId : teamId, ritual);
        } catch (IllegalArgumentException e) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "unknown room");
        }
        String jwt = meetings.token(live, identity, display, canPublish, admin);
        return Map.of(
                "token", jwt,
                "room", live,
                "canPublish", canPublish,
                "canAdmin", admin,
                "identity", identity,
                "name", display,
                "guest", guest);
    }

    /** Ports the browser should reach, including the embedded TURN relay. */
    @GetMapping("/net")
    public Map<String, Object> net() {
        return Map.of(
                "signal", "/rtc",
                "tcp", 7893,
                "udp", 7894,
                "turnUdp", 7895,
                "turn", true,
                "relayFrom", 7896,
                "relayTo", 7903);
    }

    /** Recordings already stored for this team and room. */
    @GetMapping("/recordings")
    public List<Map<String, Object>> list(@RequestParam String ritual, HttpServletRequest req) throws Exception {
        try {
            MeetingService.checkRoomId(ritual);
        } catch (IllegalArgumentException e) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "unknown ritual");
        }
        Path dir = meetings.scopeDir(scopeOf(ritual, req));
        List<Map<String, Object>> out = new ArrayList<>();
        try (Stream<Path> files = Files.list(dir)) {
            files.filter(Files::isRegularFile).map(p -> p.getFileName().toString())
                    .filter(MeetingService::recordingNameOk)
                    .filter(name -> ritual.equals(MeetingService.ritualOfRecording(name)))
                    .sorted()
                    .forEach(name -> {
                        Map<String, Object> row = new LinkedHashMap<>();
                        row.put("name", name);
                        row.put("path", "api/meetings/recordings/" + name);
                        try { row.put("bytes", Files.size(dir.resolve(name))); }
                        catch (Exception e) { row.put("bytes", 0); }
                        out.add(row);
                    });
        }
        return out;
    }

    @PostMapping(value = "/recordings", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public Map<String, Object> upload(@RequestParam String ritual,
                                      @RequestParam(defaultValue = "0") int sprint,
                                      @RequestParam("file") MultipartFile file,
                                      HttpServletRequest req) throws Exception {
        try {
            MeetingService.checkRoomId(ritual);
        } catch (IllegalArgumentException e) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "unknown ritual");
        }
        if (file == null || file.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "empty file");
        }
        if (sprint < 0 || sprint > 999) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "sprint");
        }
        Path dir = meetings.scopeDir(scopeOf(ritual, req));
        String name = ritual + "-s" + sprint + "-" + (System.currentTimeMillis() / 1000L) + ".webm";
        Path dest = dir.resolve(name).normalize();
        if (!dest.startsWith(dir)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "path");
        }
        file.transferTo(dest);
        return Map.of("name", name, "path", "api/meetings/recordings/" + name, "bytes", file.getSize());
    }

    @GetMapping("/recordings/{name}")
    public ResponseEntity<Resource> download(@PathVariable String name, HttpServletRequest req) throws Exception {
        if (!MeetingService.recordingNameOk(name)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "name");
        }
        String ritual = MeetingService.ritualOfRecording(name);
        Path dir = meetings.scopeDir(scopeOf(ritual, req));
        Path dest = dir.resolve(name).normalize();
        if (!dest.startsWith(dir) || !Files.isRegularFile(dest)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "missing");
        }
        return ResponseEntity.ok()
                .contentType(MediaType.parseMediaType("video/webm"))
                .header("Content-Disposition", "attachment; filename=\"" + name + "\"")
                .body(new FileSystemResource(dest));
    }

    /** Transcript and protocol files stored next to the recordings of this team. */
    @GetMapping("/notes")
    public List<Map<String, Object>> listNotes(@RequestParam String ritual, HttpServletRequest req) throws Exception {
        try {
            MeetingService.checkRoomId(ritual);
        } catch (IllegalArgumentException e) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "unknown ritual");
        }
        Path dir = meetings.scopeDir(scopeOf(ritual, req));
        List<Map<String, Object>> out = new ArrayList<>();
        try (Stream<Path> files = Files.list(dir)) {
            files.filter(Files::isRegularFile).map(p -> p.getFileName().toString())
                    .filter(MeetingService::noteNameOk)
                    .filter(name -> ritual.equals(MeetingService.ritualOfNote(name)))
                    .sorted()
                    .forEach(name -> {
                        Map<String, Object> row = new LinkedHashMap<>();
                        row.put("name", name);
                        row.put("path", "api/meetings/notes/" + name);
                        row.put("kind", name.endsWith("-protocol.txt") ? "protocol" : "transcript");
                        try { row.put("bytes", Files.size(dir.resolve(name))); }
                        catch (Exception e) { row.put("bytes", 0); }
                        if (name.endsWith("-transcript.txt")) {
                            row.put("status", transcripts.readStatus(dir.resolve(name)));
                        }
                        if (name.endsWith("-protocol.txt")) {
                            row.put("status", protocols.readStatus(dir.resolve(name)));
                        }
                        out.add(row);
                    });
        }
        return out;
    }

    @PostMapping(value = "/notes", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public Map<String, Object> uploadNote(@RequestParam String ritual,
                                          @RequestParam(defaultValue = "0") int sprint,
                                          @RequestParam String kind,
                                          @RequestParam(required = false) String recording,
                                          @RequestParam("file") MultipartFile file,
                                          HttpServletRequest req) throws Exception {
        try {
            MeetingService.checkRoomId(ritual);
        } catch (IllegalArgumentException e) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "unknown ritual");
        }
        if (!"transcript".equals(kind) && !"protocol".equals(kind)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "kind");
        }
        if (file == null || file.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "empty file");
        }
        if (file.getSize() > 2_000_000) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "too large");
        }
        if (sprint < 0 || sprint > 999) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "sprint");
        }
        Path dir = meetings.scopeDir(scopeOf(ritual, req));
        String name;
        if ("transcript".equals(kind) && recording != null && !recording.isBlank()) {
            if (!MeetingService.recordingNameOk(recording) || !ritual.equals(MeetingService.ritualOfRecording(recording))) {
                throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "recording");
            }
            name = MeetingService.transcriptNameOf(recording);
        } else {
            name = ritual + "-s" + sprint + "-" + (System.currentTimeMillis() / 1000L) + "-" + kind + ".txt";
        }
        if (!MeetingService.noteNameOk(name)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "name");
        }
        Path dest = dir.resolve(name).normalize();
        if (!dest.startsWith(dir)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "path");
        }
        file.transferTo(dest);
        if ("transcript".equals(kind)) {
            Files.writeString(transcripts.statusPath(dest), "draft", StandardCharsets.UTF_8);
        }
        if ("protocol".equals(kind)) {
            Files.writeString(protocols.statusPath(dest), "draft", StandardCharsets.UTF_8);
        }
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("name", name);
        out.put("path", "api/meetings/notes/" + name);
        out.put("kind", kind);
        out.put("bytes", file.getSize());
        out.put("status", "draft");
        return out;
    }

    @GetMapping("/notes/{name}")
    public ResponseEntity<Resource> downloadNote(@PathVariable String name, HttpServletRequest req) throws Exception {
        if (!MeetingService.noteNameOk(name)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "name");
        }
        String ritual = MeetingService.ritualOfNote(name);
        Path dir = meetings.scopeDir(scopeOf(ritual, req));
        Path dest = dir.resolve(name).normalize();
        if (!dest.startsWith(dir) || !Files.isRegularFile(dest)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "missing");
        }
        return ResponseEntity.ok()
                .contentType(new MediaType("text", "plain", StandardCharsets.UTF_8))
                .header("Content-Disposition", "attachment; filename=\"" + name + "\"")
                .body(new FileSystemResource(dest));
    }

    /**
     * Save the browser draft, then ask the local model to replace it when the recording is on this server.
     * The draft JSON is [{at, who, text}]. Names stay where the browsers already set them.
     */
    @PostMapping("/transcribe")
    public Map<String, Object> transcribe(@RequestParam String ritual,
                                          @RequestParam String recording,
                                          @RequestParam(defaultValue = "") String title,
                                          @RequestParam(defaultValue = "0") long recStart,
                                          @RequestParam(defaultValue = "[]") String draft,
                                          HttpServletRequest req) throws Exception {
        try {
            MeetingService.checkRoomId(ritual);
        } catch (IllegalArgumentException e) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "unknown ritual");
        }
        if (!MeetingService.recordingNameOk(recording) || !ritual.equals(MeetingService.ritualOfRecording(recording))) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "recording");
        }
        if (draft != null && draft.length() > 400_000) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "draft");
        }
        Path dir = meetings.scopeDir(scopeOf(ritual, req));
        Path rec = dir.resolve(recording).normalize();
        if (!rec.startsWith(dir) || !Files.isRegularFile(rec)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "missing");
        }
        String note = MeetingService.transcriptNameOf(recording);
        Path dest = dir.resolve(note).normalize();
        if (!dest.startsWith(dir)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "path");
        }
        transcripts.writeDraft(dest, title, draft, recStart);
        transcripts.startModel(rec, dest, title, draft, recStart, req.getHeader("Authorization"));
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("name", note);
        out.put("path", "api/meetings/notes/" + note);
        out.put("status", transcripts.readStatus(dest));
        return out;
    }

    /**
     * After the protocol draft is stored, rebuild it from the transcript.
     * The cloud model, when a key is set, receives the text. The recording stays on this server.
     */
    @PostMapping("/protocol")
    public Map<String, Object> protocol(@RequestParam String ritual,
                                        @RequestParam String protocol,
                                        @RequestParam(defaultValue = "") String transcript,
                                        @RequestParam(defaultValue = "") String title,
                                        HttpServletRequest req) throws Exception {
        try {
            MeetingService.checkRoomId(ritual);
        } catch (IllegalArgumentException e) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "unknown ritual");
        }
        if (!MeetingService.noteNameOk(protocol) || !protocol.endsWith("-protocol.txt")
                || !ritual.equals(MeetingService.ritualOfNote(protocol))) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "protocol");
        }
        Path dir = meetings.scopeDir(scopeOf(ritual, req));
        Path dest = dir.resolve(protocol).normalize();
        if (!dest.startsWith(dir) || !Files.isRegularFile(dest)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "missing");
        }
        Path tr = null;
        if (transcript != null && !transcript.isBlank()) {
            if (!MeetingService.noteNameOk(transcript) || !transcript.endsWith("-transcript.txt")
                    || !ritual.equals(MeetingService.ritualOfNote(transcript))) {
                throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "transcript");
            }
            tr = dir.resolve(transcript).normalize();
            if (!tr.startsWith(dir)) {
                throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "path");
            }
        }
        protocols.start(dest, tr, title, req.getHeader("Authorization"));
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("name", protocol);
        out.put("path", "api/meetings/notes/" + protocol);
        out.put("status", protocols.readStatus(dest));
        return out;
    }

    @GetMapping("/notes/{name}/status")
    public Map<String, Object> noteStatus(@PathVariable String name, HttpServletRequest req) throws Exception {
        if (!MeetingService.noteNameOk(name)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "name");
        }
        String ritual = MeetingService.ritualOfNote(name);
        Path dir = meetings.scopeDir(scopeOf(ritual, req));
        Path dest = dir.resolve(name).normalize();
        if (!dest.startsWith(dir) || !Files.isRegularFile(dest)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "missing");
        }
        String status = name.endsWith("-protocol.txt") ? protocols.readStatus(dest) : transcripts.readStatus(dest);
        return Map.of("name", name, "status", status, "path", "api/meetings/notes/" + name);
    }

    /** Role resolved in the default schema; missing means the caller may watch but not publish. */
    private static String roleOf(HttpServletRequest req, String name) {
        Object v = req.getAttribute(name);
        return v == null ? "" : String.valueOf(v);
    }

    /** Team id and stream id already resolved in the default schema by the interceptor. */
    private static String attr(HttpServletRequest req, String name) {
        Object v = req.getAttribute(name);
        if (v == null || String.valueOf(v).isBlank()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "team_not_found");
        }
        return String.valueOf(v);
    }

    private static String scopeOf(String ritual, HttpServletRequest req) {
        if ("pi".equals(ritual)) return "stream-" + MeetingService.safeId(attr(req, "teamStreamId"));
        return "team-" + MeetingService.safeId(attr(req, "team"));
    }

    private static UserSession session(HttpServletRequest req) {
        Object s = req.getAttribute("session");
        return s instanceof UserSession us ? us : null;
    }

    private static String cleanName(String name) {
        if (name == null) return "";
        String s = name.trim().replaceAll("\\s+", " ");
        if (s.length() > 40) s = s.substring(0, 40).trim();
        return s;
    }

    private static String slug(String name) {
        String s = name.toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9а-яё]+", "-");
        s = s.replaceAll("^-+|-+$", "");
        if (s.isBlank()) s = "guest";
        if (s.length() > 24) s = s.substring(0, 24);
        s = s.replaceAll("[^a-z0-9-]", "x");
        if (s.isBlank() || s.matches("-+")) s = "guest";
        return s;
    }
}
