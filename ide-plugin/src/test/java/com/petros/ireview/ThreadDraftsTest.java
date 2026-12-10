package com.petros.ireview;

import org.junit.jupiter.api.Test;

import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.*;

class ThreadDraftsTest {

    @Test void aDraftWaitsForTheNextViewOfItsOwnThread() {
        ThreadDrafts.keep("p|A.java:R:1", "half a quest");
        assertEquals("", ThreadDrafts.take("p|A.java:R:2"));
        assertEquals("half a quest", ThreadDrafts.take("p|A.java:R:1"));
        assertEquals("", ThreadDrafts.take("p|A.java:R:1"), "handed out twice");
    }

    @Test void nothingTypedIsNoDraft() {
        ThreadDrafts.keep("p|B", "  \n");
        ThreadDrafts.keep("p|B", null);
        assertEquals("", ThreadDrafts.take("p|B"));
    }

    @Test void aLateFailureDoesNotPushOutADraft() {
        ThreadDrafts.keep("p|C", "draft");
        ThreadDrafts.keep("p|C", "unsent");
        assertEquals("draft\nunsent", ThreadDrafts.take("p|C"));
    }

    @Test void theConversationKeepsWhatWasTypedWhenItCloses() throws Exception {
        String view = Files.readString(Path.of("src/main/java/com/petros/ireview/ThreadConversationView.java"));
        assertTrue(view.contains("input.setText(ThreadDrafts.take(draftKey))"));
        assertTrue(view.contains("if (!draftDiscarded) ThreadDrafts.keep(draftKey, input.getText())"));
        assertTrue(view.contains("input.setText(ThreadDrafts.afterFailure(input.getText(), q))"));
        assertFalse(view.contains("input.setText(q)"), "an error must not overwrite what is being typed");
    }
}
