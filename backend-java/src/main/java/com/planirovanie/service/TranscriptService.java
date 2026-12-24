package com.planirovanie.service;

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
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Writes the browser draft, then replaces it with the local model when the recording is on this server. */
@Service
public class TranscriptService {

    private final String analyticsUrl;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build();
    private final ExecutorService pool = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "vks-transcribe");
        t.setDaemon(true);
        return t;
    });

    public TranscriptService(@Value("${app.meetings.analytics-url:}") String analyticsUrl) {
        this.analyticsUrl = analyticsUrl == null ? "" : analyticsUrl.trim();
    }

    public Path statusPath(Path transcript) {
        String name = transcript.getFileName().toString();
        return transcript.resolveSibling(name + ".status");
    }

    public String readStatus(Path transcript) {
        try {
            Path st = statusPath(transcript);
            if (Files.isRegularFile(st)) return Files.readString(st, StandardCharsets.UTF_8).trim();
        } catch (Exception ignored) {
        }
        return Files.isRegularFile(transcript) ? "draft" : "missing";
    }

    public void writeDraft(Path transcript, String title, String draftJson, long recStartMs) throws Exception {
        List<TranscriptAlign.Draft> draft = TranscriptAlign.readDraft(draftJson);
        String text = TranscriptAlign.render(title, "черновик браузера", draft, List.of(), recStartMs);
        Files.writeString(transcript, text, StandardCharsets.UTF_8);
        Files.writeString(statusPath(transcript), "draft", StandardCharsets.UTF_8);
    }

    public void startModel(Path recording, Path transcript, String title, String draftJson, long recStartMs, String authorization) {
        if (analyticsUrl.isBlank() || recording == null || !Files.isRegularFile(recording)) return;
        try {
            Files.writeString(statusPath(transcript), "running", StandardCharsets.UTF_8);
        } catch (Exception ignored) {
        }
        pool.execute(() -> runModel(recording, transcript, title, draftJson, recStartMs, authorization));
    }

    private void runModel(Path recording, Path transcript, String title, String draftJson, long recStartMs, String authorization) {
        try {
            byte[] audio = Files.readAllBytes(recording);
            HttpRequest.Builder req = HttpRequest.newBuilder(URI.create(analyticsUrl.replaceAll("/$", "") + "/analytics/transcribe"))
                    .timeout(Duration.ofMinutes(12))
                    .header("Content-Type", "application/octet-stream")
                    .POST(HttpRequest.BodyPublishers.ofByteArray(audio));
            if (authorization != null && !authorization.isBlank()) req.header("Authorization", authorization);
            HttpResponse<String> res = http.send(req.build(), HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
            if (res.statusCode() != 200) {
                Files.writeString(statusPath(transcript), "draft", StandardCharsets.UTF_8);
                return;
            }
            List<TranscriptAlign.Segment> segments = TranscriptAlign.readSegments(res.body());
            if (segments.isEmpty()) {
                Files.writeString(statusPath(transcript), "draft", StandardCharsets.UTF_8);
                return;
            }
            List<TranscriptAlign.Draft> draft = TranscriptAlign.readDraft(draftJson);
            String text = TranscriptAlign.render(title, "полная расшифровка", draft, segments, recStartMs);
            Files.writeString(transcript, text, StandardCharsets.UTF_8);
            Files.writeString(statusPath(transcript), "final", StandardCharsets.UTF_8);
        } catch (Exception e) {
            try {
                Files.writeString(statusPath(transcript), "draft", StandardCharsets.UTF_8);
            } catch (Exception ignored) {
            }
        }
    }
}
