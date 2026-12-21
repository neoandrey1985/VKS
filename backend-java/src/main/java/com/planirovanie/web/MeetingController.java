package com.planirovanie.web;

import com.planirovanie.entity.UserSession;
import com.planirovanie.service.MeetingService;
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

    public MeetingController(MeetingService meetings) {
        this.meetings = meetings;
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
