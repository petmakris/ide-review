package com.petros.ireview;

import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ReviewAnchorTest {

    @Test void singleLineTailIsItsOwnStart() {
        assertEquals(42, ReviewAnchor.startLine("42"));
    }

    @Test void rangeTailStartsAtItsFirstLine() {
        // The regression: Integer.parseInt("111-117") throws, and every caller
        // treated that as "not a line" — dropping range threads from the gutter
        // and from the stale check.
        assertEquals(111, ReviewAnchor.startLine("111-117"));
    }

    @Test void nonNumericTailHasNoLine() {
        assertEquals(-1, ReviewAnchor.startLine("__general__"));
        assertEquals(-1, ReviewAnchor.startLine(""));
        assertEquals(-1, ReviewAnchor.startLine(null));
        assertEquals(-1, ReviewAnchor.startLine("-5"));
        assertEquals(-1, ReviewAnchor.startLine("0"));
    }

    @Test void onlyTheWholePrAnchorIsGeneral() {
        assertTrue(ReviewAnchor.isGeneral("__general__"));
        assertFalse(ReviewAnchor.isGeneral("src/Foo.java:R:42"));
    }

    @Test void aFileNameWithAColonSplitsAsTheGutterBuiltIt() {
        assertArrayEquals(new String[]{"docs/a:b.md", "R", "3-5"}, ReviewAnchor.split("docs/a:b.md:R:3-5"));
        assertArrayEquals(new String[]{"\u03b1\u03b2\u03b3.md", "L", "1"}, ReviewAnchor.split("\u03b1\u03b2\u03b3.md:L:1"));
        assertArrayEquals(new String[]{"__general__"}, ReviewAnchor.split("__general__"));
    }

    @Test void noCallerSplitsAnAnchorByHand() throws Exception {
        try (var files = java.nio.file.Files.walk(java.nio.file.Path.of("src/main/java"))) {
            for (var f : files.filter(java.nio.file.Files::isRegularFile).toList()) {
                assertFalse(java.nio.file.Files.readString(f).contains(".split(\":\""), f + " splits on every colon");
            }
        }
    }
}
