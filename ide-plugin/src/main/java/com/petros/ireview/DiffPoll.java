package com.petros.ireview;

import javax.swing.Timer;
import java.util.function.BooleanSupplier;

/**
 * Waits on the UI thread for something the IDE opens in its own time, a bounded number of looks:
 * then exactly one of {@code onReady} and {@code onGiveUp} runs, unless it was stopped first.
 */
final class DiffPoll {

    private final Timer timer;
    private int looks;
    private boolean stopped;

    DiffPoll(int everyMs, int maxLooks, BooleanSupplier ready, Runnable onReady, Runnable onGiveUp) {
        timer = new Timer(everyMs, null);
        timer.addActionListener(e -> {
            if (stopped) return;
            looks++;
            boolean now = ready.getAsBoolean();
            if (!now && looks < maxLooks) return;
            stop();
            (now ? onReady : onGiveUp).run();
        });
    }

    void start() { timer.start(); }

    void stop() {
        stopped = true;
        timer.stop();
    }
}
