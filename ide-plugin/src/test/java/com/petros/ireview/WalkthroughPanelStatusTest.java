package com.petros.ireview;

import com.petros.ireview.DaemonSessionClient.State;
import org.junit.jupiter.api.Test;

import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.*;

class WalkthroughPanelStatusTest {

    @Test void aProblemIsSaidEvenWhenNoTourCouldBeLoaded() throws Exception {
        assertEquals("Couldn't load the steps", WalkthroughPanel.statusText(State.ACTIVE, "Couldn't load the steps", true));
        String src = Files.readString(Path.of("src/main/java/com/petros/ireview/WalkthroughPanel.java"));
        assertTrue(src.contains("showStatus(true);"), "the panel with no tour must show the footer too");
    }

    @Test void aTourThatIsGoneLeavesNoOldStatusBehind() {
        assertEquals("", WalkthroughPanel.statusText(State.DORMANT, null, true));
        assertEquals("session ended — read only", WalkthroughPanel.statusText(State.ENDED, null, false));
    }

    @Test void aQuestionThatWasNotSentGoesBackIntoTheBox() throws Exception {
        assertEquals("why?", ThreadDrafts.afterFailure("", "why?"));
        assertEquals("a newer one", ThreadDrafts.afterFailure("a newer one", "why?"));
        String src = Files.readString(Path.of("src/main/java/com/petros/ireview/WalkthroughPanel.java"));
        assertTrue(src.contains("ask.setText(ThreadDrafts.afterFailure(ask.getText(), text))"));
    }
}
