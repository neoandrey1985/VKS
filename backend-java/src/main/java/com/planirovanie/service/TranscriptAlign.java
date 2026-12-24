package com.planirovanie.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;

/** Builds a named transcript. Model segments take the speaker from the nearest browser line. */
public final class TranscriptAlign {

    private static final ObjectMapper JSON = new ObjectMapper();
    private static final DateTimeFormatter CLOCK = DateTimeFormatter.ofPattern("HH:mm:ss")
            .withZone(ZoneId.systemDefault());
    private static final double WINDOW_SEC = 12;

    private TranscriptAlign() {}

    public record Draft(long at, String who, String text) {}
    public record Segment(double start, double end, String text) {}

    public static List<Draft> readDraft(String raw) {
        List<Draft> out = new ArrayList<>();
        if (raw == null || raw.isBlank()) return out;
        try {
            JsonNode arr = JSON.readTree(raw);
            if (!arr.isArray()) return out;
            for (JsonNode n : arr) {
                String text = clip(n.path("text").asText(""), 500);
                if (text.isBlank()) continue;
                String who = clip(n.path("who").asText("Участник"), 40);
                if (who.isBlank()) who = "Участник";
                out.add(new Draft(n.path("at").asLong(0), who, text));
            }
        } catch (Exception ignored) {
            return out;
        }
        return out;
    }

    public static List<Segment> readSegments(String raw) {
        List<Segment> out = new ArrayList<>();
        if (raw == null || raw.isBlank()) return out;
        try {
            JsonNode root = JSON.readTree(raw);
            JsonNode arr = root.isArray() ? root : root.path("segments");
            if (!arr.isArray()) return out;
            for (JsonNode n : arr) {
                String text = clip(n.path("text").asText(""), 500);
                if (text.isBlank()) continue;
                out.add(new Segment(n.path("start").asDouble(0), n.path("end").asDouble(0), text));
            }
        } catch (Exception ignored) {
            return out;
        }
        return out;
    }

    public static String render(String title, String status, List<Draft> draft, List<Segment> segments, long recStartMs) {
        StringBuilder sb = new StringBuilder();
        sb.append("Транскрипт: ").append(title == null || title.isBlank() ? "встреча" : title).append('\n');
        sb.append("Статус: ").append(status == null ? "черновик" : status).append('\n');
        if (segments != null && !segments.isEmpty()) {
            long origin = recStartMs > 0 ? recStartMs : firstAt(draft);
            for (Segment seg : segments) {
                double mid = (seg.start + seg.end) / 2.0;
                String who = speakerAt(draft, origin, mid);
                long at = origin > 0 ? origin + Math.round(seg.start * 1000) : 0;
                sb.append(clock(at)).append("  ").append(who).append(": ").append(seg.text).append('\n');
            }
        } else if (draft != null) {
            for (Draft line : draft) {
                sb.append(clock(line.at)).append("  ").append(line.who).append(": ").append(line.text).append('\n');
            }
        }
        return sb.toString();
    }

    public static String speakerAt(List<Draft> draft, long origin, double midSec) {
        if (draft == null || draft.isEmpty() || origin <= 0) return "Участник";
        Draft best = null;
        double bestGap = WINDOW_SEC;
        for (Draft line : draft) {
            if (line.at <= 0) continue;
            double t = (line.at - origin) / 1000.0;
            double gap = Math.abs(t - midSec);
            if (gap <= bestGap) {
                bestGap = gap;
                best = line;
            }
        }
        return best == null ? "Участник" : best.who;
    }

    private static long firstAt(List<Draft> draft) {
        if (draft == null) return 0;
        for (Draft line : draft) if (line.at > 0) return line.at;
        return 0;
    }

    private static String clock(long at) {
        if (at <= 0) return "--:--:--";
        return CLOCK.format(Instant.ofEpochMilli(at));
    }

    private static String clip(String value, int max) {
        if (value == null) return "";
        String s = value.trim().replace('\n', ' ');
        return s.length() <= max ? s : s.substring(0, max);
    }
}
