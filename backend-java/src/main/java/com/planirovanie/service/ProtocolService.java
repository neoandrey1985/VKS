package com.planirovanie.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Builds the protocol from the transcript. Cloud model sees text only. */
@Service
public class ProtocolService {

    private final String analyticsUrl;
    private final TranscriptService transcripts;
    private final ObjectMapper json = new ObjectMapper();
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build();
    private final ExecutorService pool = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "vks-protocol");
        t.setDaemon(true);
        return t;
    });

    public ProtocolService(@Value("${app.meetings.analytics-url:}") String analyticsUrl,
                           TranscriptService transcripts) {
        this.analyticsUrl = analyticsUrl == null ? "" : analyticsUrl.trim();
        this.transcripts = transcripts;
    }

    public Path statusPath(Path protocol) {
        return protocol.resolveSibling(protocol.getFileName().toString() + ".status");
    }

    public String readStatus(Path protocol) {
        try {
            Path st = statusPath(protocol);
            if (Files.isRegularFile(st)) return Files.readString(st, StandardCharsets.UTF_8).trim();
        } catch (Exception ignored) {
        }
        return Files.isRegularFile(protocol) ? "draft" : "missing";
    }

    public void start(Path protocol, Path transcript, String title, String authorization) {
        try {
            Files.writeString(statusPath(protocol), analyticsUrl.isBlank() ? "draft" : "running", StandardCharsets.UTF_8);
        } catch (Exception ignored) {
        }
        if (analyticsUrl.isBlank() || protocol == null || !Files.isRegularFile(protocol)) return;
        pool.execute(() -> run(protocol, transcript, title, authorization));
    }

    private void run(Path protocol, Path transcript, String title, String authorization) {
        try {
            waitForTranscript(transcript);
            String draft = Files.isRegularFile(protocol) ? Files.readString(protocol, StandardCharsets.UTF_8) : "";
            String text = transcript != null && Files.isRegularFile(transcript)
                    ? Files.readString(transcript, StandardCharsets.UTF_8) : "";
            Map<String, String> payload = new LinkedHashMap<>();
            payload.put("title", title == null ? "" : title);
            payload.put("transcript", text);
            payload.put("draft", draft);
            HttpRequest.Builder req = HttpRequest.newBuilder(URI.create(analyticsUrl.replaceAll("/$", "") + "/analytics/protocol"))
                    .timeout(Duration.ofMinutes(3))
                    .header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString(json.writeValueAsString(payload), StandardCharsets.UTF_8));
            if (authorization != null && !authorization.isBlank()) req.header("Authorization", authorization);
            HttpResponse<String> res = http.send(req.build(), HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
            if (res.statusCode() != 200) {
                Files.writeString(statusPath(protocol), "draft", StandardCharsets.UTF_8);
                return;
            }
            JsonNode body = json.readTree(res.body());
            String built = body.path("text").asText("").trim();
            if (built.isEmpty()) {
                Files.writeString(statusPath(protocol), "draft", StandardCharsets.UTF_8);
                return;
            }
            Files.writeString(protocol, built, StandardCharsets.UTF_8);
            String source = body.path("source").asText("template");
            Files.writeString(statusPath(protocol), "cloud".equals(source) ? "final" : "template", StandardCharsets.UTF_8);
        } catch (Exception e) {
            try {
                Files.writeString(statusPath(protocol), "draft", StandardCharsets.UTF_8);
            } catch (Exception ignored) {
            }
        }
    }

    private void waitForTranscript(Path transcript) throws InterruptedException {
        if (transcript == null) return;
        for (int i = 0; i < 150; i++) {
            String st = transcripts.readStatus(transcript);
            if (!"running".equals(st)) return;
            Thread.sleep(5000);
        }
    }
}
