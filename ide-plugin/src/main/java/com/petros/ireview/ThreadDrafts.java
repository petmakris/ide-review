package com.petros.ireview;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Questions typed but not sent, per thread. A popup or a panel view closes on its own when the
 * daemon goes away, when it is opened again elsewhere, or when the user goes back to the list; what
 * was typed waits here for the next view of the same thread. No IntelliJ imports.
 */
final class ThreadDrafts {

    private static final Map<String, String> KEPT = new ConcurrentHashMap<>();

    private ThreadDrafts() {}

    static void keep(String thread, String text) {
        if (text != null && !text.isBlank()) KEPT.merge(thread, text, (a, b) -> a.equals(b) ? a : a + "\n" + b);
    }

    /** The draft of a thread, or ""; it is handed out once. */
    static String take(String thread) {
        String text = KEPT.remove(thread);
        return text == null ? "" : text;
    }

    /** What the box holds after a question could not be sent: the question, unless another one is being typed. */
    static String afterFailure(String typed, String unsent) {
        return typed.isBlank() ? unsent : typed;
    }
}
