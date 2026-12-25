package com.planirovanie;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import java.nio.charset.StandardCharsets;
import java.util.Base64;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
@TestPropertySource(properties = {
        "app.auth.enabled=true",
        "app.auth.seed-defaults=true",
        "app.meetings.api-key=streams",
        "app.meetings.api-secret=streams-livekit-dev-secret-32b",
        "app.meetings.recordings-dir=target/meet-recordings-test",
        "spring.datasource.url=jdbc:h2:mem:streams_meet;MODE=PostgreSQL;DB_CLOSE_DELAY=-1"
})
class MeetingTest {

    @Autowired MockMvc mvc;
    @Autowired ObjectMapper om;

    private String login(String user, String pass) throws Exception {
        MvcResult r = mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"username\":\"" + user + "\",\"password\":\"" + pass + "\"}"))
                .andExpect(status().isOk()).andReturn();
        return om.readTree(r.getResponse().getContentAsString()).get("token").asText();
    }

    private static String payload(String jwt) {
        String[] p = jwt.split("\\.");
        return new String(Base64.getUrlDecoder().decode(p[1]), StandardCharsets.UTF_8);
    }

    private String team2(String admin) throws Exception {
        MvcResult r = mvc.perform(post("/api/org/teams")
                        .header("Authorization", "Bearer " + admin)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"name\":\"Касса\",\"streamId\":\"s1\",\"template\":\"empty\"}"))
                .andExpect(status().isOk()).andReturn();
        return om.readTree(r.getResponse().getContentAsString()).get("id").asText();
    }

    @Test
    void tokenMatchesRoleAndRecordingStaysInsideTheTeam() throws Exception {
        JsonNode guest = om.readTree(mvc.perform(get("/api/meetings/token").param("ritual", "daily")
                        .param("name", "Гость Анна").header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        String guestClaim = payload(guest.get("token").asText());
        assertTrue(guestClaim.contains("\"room\":\"t-t1-daily\""), guestClaim);
        assertTrue(guest.get("guest").asBoolean());
        assertTrue(guest.get("canPublish").asBoolean());
        assertFalse(guest.get("canAdmin").asBoolean());
        assertTrue(guestClaim.contains("\"name\":\"Гость Анна\""), guestClaim);
        mvc.perform(get("/api/meetings/token").param("ritual", "daily"))
                .andExpect(status().isNotFound());

        String viewer = login("viewer", "viewer123");
        JsonNode view = om.readTree(mvc.perform(get("/api/meetings/token").param("ritual", "daily")
                        .header("Authorization", "Bearer " + viewer).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        String viewClaim = payload(view.get("token").asText());
        assertTrue(viewClaim.contains("\"room\":\"t-t1-daily\""), viewClaim);
        assertTrue(viewClaim.contains("\"canPublish\":false"), viewClaim);
        assertFalse(view.get("canPublish").asBoolean());

        String editor = login("editor", "editor123");
        JsonNode ed = om.readTree(mvc.perform(get("/api/meetings/token").param("ritual", "pi")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        String edClaim = payload(ed.get("token").asText());
        assertTrue(edClaim.contains("\"room\":\"s-s1-pi\""), edClaim);
        assertTrue(edClaim.contains("\"canPublish\":true"), edClaim);
        assertTrue(ed.get("canPublish").asBoolean());
        assertFalse(ed.get("canAdmin").asBoolean());
        JsonNode hostEd = om.readTree(mvc.perform(get("/api/meetings/token").param("ritual", "daily").param("host", "1")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        assertTrue(hostEd.get("canAdmin").asBoolean());
        JsonNode hostView = om.readTree(mvc.perform(get("/api/meetings/token").param("ritual", "daily").param("host", "1")
                        .header("Authorization", "Bearer " + viewer).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        assertFalse(hostView.get("canAdmin").asBoolean());
        assertFalse(hostView.get("canPublish").asBoolean());

        String admin = login("admin", "admin123");
        JsonNode ad = om.readTree(mvc.perform(get("/api/meetings/token").param("ritual", "demo")
                        .header("Authorization", "Bearer " + admin).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        assertTrue(payload(ad.get("token").asText()).contains("\"roomAdmin\":true"));
        assertTrue(ad.get("canAdmin").asBoolean());
        assertTrue(payload(ad.get("token").asText()).contains("\"room\":\"t-t1-demo\""));

        mvc.perform(get("/api/meetings/token").param("ritual", "nope")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isBadRequest());

        byte[] body = new byte[]{0x1a, 0x45, 0x3f, 0x7a, 9, 8, 7};
        MockMultipartFile file = new MockMultipartFile("file", "a.webm", "video/webm", body);
        JsonNode saved = om.readTree(mvc.perform(multipart("/api/meetings/recordings")
                        .file(file).param("ritual", "daily").param("sprint", "4")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        String name = saved.get("name").asText();
        assertTrue(name.startsWith("daily-s4-") && name.endsWith(".webm"), name);
        byte[] got = mvc.perform(get("/api/meetings/recordings/" + name)
                        .header("Authorization", "Bearer " + viewer).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsByteArray();
        assertEquals(body.length, got.length);
        assertEquals(0x1a, got[0] & 0xff);

        String other = team2(admin);
        mvc.perform(get("/api/meetings/recordings/" + name)
                        .header("Authorization", "Bearer " + admin).header("X-Team-Id", other))
                .andExpect(status().isNotFound());
        JsonNode otherRoom = om.readTree(mvc.perform(get("/api/meetings/token").param("ritual", "daily")
                        .header("Authorization", "Bearer " + admin).header("X-Team-Id", other))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        assertTrue(payload(otherRoom.get("token").asText()).contains("\"room\":\"t-" + other + "-daily\""));
        JsonNode otherPi = om.readTree(mvc.perform(get("/api/meetings/token").param("ritual", "pi")
                        .header("Authorization", "Bearer " + admin).header("X-Team-Id", other))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        assertTrue(payload(otherPi.get("token").asText()).contains("\"room\":\"s-s1-pi\""));
        assertTrue(otherPi.get("canPublish").asBoolean());

        mvc.perform(multipart("/api/meetings/recordings").file(file).param("ritual", "daily").param("sprint", "4")
                        .header("Authorization", "Bearer " + viewer).header("X-Team-Id", "t1"))
                .andExpect(status().isOk());
        mvc.perform(get("/api/meetings/recordings/not-a-recording.txt")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isBadRequest());

        JsonNode custom = om.readTree(mvc.perform(get("/api/meetings/token").param("room", "cmeet01")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        assertTrue(payload(custom.get("token").asText()).contains("\"room\":\"t-t1-cmeet01\""));
        assertTrue(custom.get("canPublish").asBoolean());
        JsonNode held = om.readTree(mvc.perform(get("/api/meetings/token").param("room", "cmeet01").param("publish", "0")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        assertFalse(held.get("canPublish").asBoolean());
        mvc.perform(get("/api/meetings/token").param("room", "../etc")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isBadRequest());

        JsonNode customFile = om.readTree(mvc.perform(multipart("/api/meetings/recordings")
                        .file(file).param("ritual", "cmeet01").param("sprint", "1")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        String customName = customFile.get("name").asText();
        assertTrue(customName.startsWith("cmeet01-s1-") && customName.endsWith(".webm"), customName);
        mvc.perform(get("/api/meetings/recordings/" + customName)
                        .header("Authorization", "Bearer " + admin).header("X-Team-Id", other))
                .andExpect(status().isNotFound());
        mvc.perform(get("/api/meetings/recordings/" + customName)
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk());
    }

    @Test
    void guestLinkExpiryServerRecordingsAndTurnPorts() throws Exception {
        JsonNode net = om.readTree(mvc.perform(get("/api/meetings/net"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        assertEquals(7893, net.get("tcp").asInt());
        assertEquals(7894, net.get("udp").asInt());
        assertEquals(7895, net.get("turnUdp").asInt());
        assertTrue(net.get("turn").asBoolean());

        String editor = login("editor", "editor123");
        JsonNode state = om.readTree(mvc.perform(get("/api/state")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        var body = om.createObjectNode();
        body.set("state", state.get("state"));
        var rooms = (com.fasterxml.jackson.databind.node.ArrayNode) body.with("state").withArray("rooms");
        var expired = rooms.addObject();
        expired.put("id", "cguest01");
        expired.put("title", "Гостевая");
        expired.put("mode", "saved");
        expired.put("guestUntil", 1);
        mvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put("/api/state")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(om.writeValueAsBytes(body)))
                .andExpect(status().isOk());

        mvc.perform(get("/api/meetings/token").param("room", "cguest01").param("name", "Гость")
                        .header("X-Team-Id", "t1"))
                .andExpect(status().isGone());
        mvc.perform(get("/api/meetings/token").param("room", "cguest01")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk());

        JsonNode listed = om.readTree(mvc.perform(get("/api/meetings/recordings").param("ritual", "daily")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        assertTrue(listed.isArray());
        mvc.perform(get("/api/meetings/recordings").param("ritual", "daily").header("X-Team-Id", "t1"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void transcriptAndProtocolStayNextToTheRecording() throws Exception {
        String editor = login("editor", "editor123");
        String viewer = login("viewer", "viewer123");
        byte[] audio = new byte[]{0x1a, 0x45, 0x3f, 0x7a, 1, 2, 3};
        MockMultipartFile rec = new MockMultipartFile("file", "a.webm", "video/webm", audio);
        JsonNode saved = om.readTree(mvc.perform(multipart("/api/meetings/recordings")
                        .file(rec).param("ritual", "daily").param("sprint", "2")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        String recording = saved.get("name").asText();

        MockMultipartFile proto = new MockMultipartFile("file", "p.txt", "text/plain",
                "Протокол: планёрка\nУчастники: Анна".getBytes(StandardCharsets.UTF_8));
        JsonNode protoSaved = om.readTree(mvc.perform(multipart("/api/meetings/notes")
                        .file(proto).param("ritual", "daily").param("sprint", "2").param("kind", "protocol")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        String protoName = protoSaved.get("name").asText();
        assertTrue(protoName.endsWith("-protocol.txt"), protoName);
        String protoText = mvc.perform(get("/api/meetings/notes/" + protoName)
                        .header("Authorization", "Bearer " + viewer).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString(StandardCharsets.UTF_8);
        assertTrue(protoText.contains("Анна"), protoText);

        JsonNode job = om.readTree(mvc.perform(post("/api/meetings/transcribe")
                        .param("ritual", "daily")
                        .param("recording", recording)
                        .param("title", "Дэйли")
                        .param("recStart", "1700000000000")
                        .param("draft", "[{\"at\":1700000001000,\"who\":\"Анна\",\"text\":\"начинаем\"}]")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        String trName = job.get("name").asText();
        assertTrue(trName.endsWith("-transcript.txt"), trName);
        assertEquals(recording.substring(0, recording.length() - 5) + "-transcript.txt", trName);
        String draft = mvc.perform(get("/api/meetings/notes/" + trName)
                        .header("Authorization", "Bearer " + viewer).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString(StandardCharsets.UTF_8);
        assertTrue(draft.contains("Анна: начинаем"), draft);
        JsonNode st = om.readTree(mvc.perform(get("/api/meetings/notes/" + trName + "/status")
                        .header("Authorization", "Bearer " + viewer).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        assertEquals("draft", st.get("status").asText());

        JsonNode protoJob = om.readTree(mvc.perform(post("/api/meetings/protocol")
                        .param("ritual", "daily")
                        .param("protocol", protoName)
                        .param("transcript", recording.substring(0, recording.length() - 5) + "-transcript.txt")
                        .param("title", "Дэйли")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        assertEquals("draft", protoJob.get("status").asText());
        JsonNode protoSt = om.readTree(mvc.perform(get("/api/meetings/notes/" + protoName + "/status")
                        .header("Authorization", "Bearer " + viewer).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        assertEquals("draft", protoSt.get("status").asText());
        String protoKept = mvc.perform(get("/api/meetings/notes/" + protoName)
                        .header("Authorization", "Bearer " + viewer).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString(StandardCharsets.UTF_8);
        assertTrue(protoKept.contains("Анна"), protoKept);

        mvc.perform(multipart("/api/meetings/notes")
                        .file(proto).param("ritual", "daily").param("sprint", "2").param("kind", "protocol")
                        .header("Authorization", "Bearer " + viewer).header("X-Team-Id", "t1"))
                .andExpect(status().isOk());
        mvc.perform(post("/api/meetings/protocol")
                        .param("ritual", "daily").param("protocol", protoName)
                        .header("Authorization", "Bearer " + viewer).header("X-Team-Id", "t1"))
                .andExpect(status().isOk());
        mvc.perform(get("/api/meetings/notes/not-a-note.txt")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isBadRequest());
    }

    @Test
    void ownRoomsStayWithTheCreator() throws Exception {
        String editor = login("editor", "editor123");
        String viewer = login("viewer", "viewer123");
        mvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put("/api/meetings/rooms")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"rooms\":[{\"id\":\"ceditor1\",\"title\":\"Комната редактора\",\"mode\":\"saved\"}]}"))
                .andExpect(status().isOk());
        mvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put("/api/meetings/rooms")
                        .header("Authorization", "Bearer " + viewer).header("X-Team-Id", "t1")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"rooms\":[{\"id\":\"cviewer1\",\"title\":\"Комната наблюдателя\",\"mode\":\"saved\"}]}"))
                .andExpect(status().isOk());

        JsonNode editorRooms = om.readTree(mvc.perform(get("/api/state")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString()).get("state").get("rooms");
        JsonNode viewerRooms = om.readTree(mvc.perform(get("/api/state")
                        .header("Authorization", "Bearer " + viewer).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString()).get("state").get("rooms");
        assertTrue(roomIds(editorRooms).contains("ceditor1"), editorRooms.toString());
        assertFalse(roomIds(editorRooms).contains("cviewer1"), editorRooms.toString());
        assertTrue(roomIds(viewerRooms).contains("cviewer1"), viewerRooms.toString());
        assertFalse(roomIds(viewerRooms).contains("ceditor1"), viewerRooms.toString());

        mvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put("/api/state")
                        .header("Authorization", "Bearer " + viewer).header("X-Team-Id", "t1")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"state\":{\"params\":{\"name\":\"hack\"}}}"))
                .andExpect(status().isForbidden());

        JsonNode editorAgain = om.readTree(mvc.perform(get("/api/state")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        var body = om.createObjectNode();
        body.set("state", editorAgain.get("state"));
        mvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put("/api/state")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(om.writeValueAsBytes(body)))
                .andExpect(status().isOk());
        JsonNode viewerKept = om.readTree(mvc.perform(get("/api/state")
                        .header("Authorization", "Bearer " + viewer).header("X-Team-Id", "t1"))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString()).get("state").get("rooms");
        assertTrue(roomIds(viewerKept).contains("cviewer1"), viewerKept.toString());

        mvc.perform(get("/api/meetings/token").param("room", "cviewer1")
                        .header("Authorization", "Bearer " + editor).header("X-Team-Id", "t1"))
                .andExpect(status().isOk());
    }

    private static java.util.List<String> roomIds(JsonNode rooms) {
        java.util.List<String> ids = new java.util.ArrayList<>();
        if (rooms != null && rooms.isArray()) {
            for (JsonNode room : rooms) if (room != null && room.has("id")) ids.add(room.get("id").asText());
        }
        return ids;
    }
}
