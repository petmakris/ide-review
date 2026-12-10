package com.petros.ireview;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;

class WalkthroughInlayLineTest {

    @Test void aFileThatBecameEmptyStillHasALineToSitUnder() {
        assertEquals(0, WalkthroughInlay.lineIndex(12, 0));
    }

    @Test void theLineIsKeptInsideTheFile() {
        assertEquals(11, WalkthroughInlay.lineIndex(12, 40));
        assertEquals(4, WalkthroughInlay.lineIndex(12, 5));
        assertEquals(0, WalkthroughInlay.lineIndex(0, 5));
    }
}
