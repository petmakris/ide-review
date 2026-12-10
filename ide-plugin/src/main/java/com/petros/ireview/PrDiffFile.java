package com.petros.ireview;

import java.util.List;

/** Which of a pull request's changed files an anchor's path means. No IntelliJ imports. */
final class PrDiffFile {

    /** One changed file's paths before and after; either is null for an added or a deleted file. */
    record Change(String before, String after) {}

    private PrDiffFile() {}

    /**
     * The index of the change {@code path} (project-relative, or absolute) names, or -1. The file of
     * that exact path wins over one that only ends with it, and only whole folder names count.
     */
    static int indexOf(List<Change> changes, String projectBase, String path) {
        String exact = projectBase == null || path.startsWith("/") ? path : projectBase + "/" + path;
        for (int i = 0; i < changes.size(); i++) {
            Change c = changes.get(i);
            if (exact.equals(c.after()) || exact.equals(c.before())) return i;
        }
        for (int i = 0; i < changes.size(); i++) {
            Change c = changes.get(i);
            if (endsWith(c.after(), path) || endsWith(c.before(), path)) return i;
        }
        return -1;
    }

    private static boolean endsWith(String file, String path) {
        return file != null && (file.equals(path) || file.endsWith("/" + path));
    }
}
