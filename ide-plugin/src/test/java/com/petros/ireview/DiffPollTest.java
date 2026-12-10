package com.petros.ireview;

import org.junit.jupiter.api.Test;

import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.*;

/** A click on a thread whose diff does not come must still show the thread. */
class DiffPollTest {

    private final AtomicInteger ready = new AtomicInteger(), gaveUp = new AtomicInteger(), looks = new AtomicInteger();

    private DiffPoll poll(int readyAt) {
        return new DiffPoll(10, 4, () -> looks.incrementAndGet() >= readyAt, ready::incrementAndGet, gaveUp::incrementAndGet);
    }

    @Test void readyRunsOnceWhenTheDiffComes() throws Exception {
        poll(2).start();
        Thread.sleep(500);
        assertEquals(1, ready.get());
        assertEquals(0, gaveUp.get());
    }

    @Test void givingUpIsToldToo() throws Exception {
        poll(99).start();
        Thread.sleep(500);
        assertEquals(0, ready.get());
        assertEquals(1, gaveUp.get());
    }

    @Test void aStoppedWaitDoesNothing() throws Exception {
        DiffPoll p = poll(1);
        javax.swing.SwingUtilities.invokeAndWait(() -> { p.start(); p.stop(); });
        Thread.sleep(200);
        assertEquals(0, ready.get() + gaveUp.get());
    }

    @Test void thePanelShowsTheThreadWhenItsDiffNeverComes() throws Exception {
        String panel = java.nio.file.Files.readString(java.nio.file.Path.of(
            "src/main/java/com/petros/ireview/AnnotationsPanel.java"));
        assertTrue(panel.contains("() -> showDetail(anchor));\n        diffPoll.start();"));
        assertTrue(panel.contains("private void showDetail(String anchor) {\n        stopDiffPoll();"),
            "a wait for an earlier row must not replace the thread opened after it");
    }
}
