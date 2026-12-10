package com.petros.ireview;

import org.junit.jupiter.api.Test;

import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.*;

/** A project closed while something of it is still on its way: no IDE runs here, so the guards are read in the source. */
class ClosedProjectTest {

    private static String source(String file) throws Exception {
        return Files.readString(Path.of("src/main/" + file));
    }

    @Test void ghAnsweringAfterTheProjectClosedDoesNothing() throws Exception {
        String s = source("java/com/petros/ireview/GhPrDiffOpener.java");
        int gone = s.indexOf("if (project.isDisposed()) return;");
        assertTrue(gone > s.indexOf("resolveNodeId(repoRoot, prNumber)"), "gh takes up to a minute");
        assertTrue(gone > 0 && gone < s.indexOf("project.getService("), "a closed project has no services");
        assertTrue(s.contains("if (!project.isDisposed()) GhPrDiffDriver.open("));
    }

    @Test void aDiffCancelledByTheProjectClosingIsNotReportedAsAFailure() throws Exception {
        String s = source("kotlin/com/petros/ireview/GhPrDiffDriver.kt");
        int cancelled = s.indexOf("catch (c: CancellationException)");
        assertTrue(cancelled > 0 && cancelled < s.indexOf("catch (t: Throwable)"));
    }

    @Test void theInlineCardIsNotAttachedToAClosedProject() throws Exception {
        String s = source("java/com/petros/ireview/WalkthroughService.java");
        String apply = s.substring(s.indexOf("private void applyInlineVisible"));
        assertTrue(apply.contains("}, project.getDisposed());"));
    }
}
