package com.planirovanie;

import com.planirovanie.service.TranscriptAlign;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class TranscriptAlignTest {

    @Test
    void modelTextKeepsTheBrowserSpeaker() {
        long start = 1_700_000_000_000L;
        List<TranscriptAlign.Draft> draft = List.of(
                new TranscriptAlign.Draft(start + 1000, "Анна", "начинаем"),
                new TranscriptAlign.Draft(start + 8000, "Борис", "готово")
        );
        List<TranscriptAlign.Segment> segs = List.of(
                new TranscriptAlign.Segment(0.4, 2.0, "начинаем встречу"),
                new TranscriptAlign.Segment(7.2, 9.0, "всё готово")
        );
        String text = TranscriptAlign.render("Планёрка", "полная расшифровка", draft, segs, start);
        assertTrue(text.contains("Анна: начинаем встречу"), text);
        assertTrue(text.contains("Борис: всё готово"), text);
        assertTrue(text.contains("полная расшифровка"), text);
    }

    @Test
    void farSegmentStaysUnnamed() {
        long start = 1_700_000_000_000L;
        List<TranscriptAlign.Draft> draft = List.of(new TranscriptAlign.Draft(start + 1000, "Анна", "привет"));
        assertEquals("Участник", TranscriptAlign.speakerAt(draft, start, 40));
        assertEquals("Анна", TranscriptAlign.speakerAt(draft, start, 1.2));
    }
}
