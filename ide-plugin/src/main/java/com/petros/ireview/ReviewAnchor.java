package com.petros.ireview;

/**
 * Parsing for the anchor strings the review server stores.
 *
 * Two shapes exist (see ask_diff/SKILL.md):
 *   <path>:<L|R>:<line>            a single diff line
 *   <path>:<L|R>:<start>-<end>     a range of diff lines
 * plus the whole-PR anchor {@code __general__}, which has no location at all.
 *
 * Pure and Swing-free. Every caller that needs "which line is this?" goes
 * through {@link #startLine} — hand-rolled {@code Integer.parseInt} on the tail
 * silently dropped every range anchor from the gutter and the stale check.
 */
public final class ReviewAnchor {

    /** The anchor the server uses for a comment on the PR as a whole. */
    public static final String GENERAL = "__general__";

    private ReviewAnchor() {}

    /**
     * First line of an anchor tail ({@code "42"} or {@code "42-48"}),
     * 1-based as stored, or -1 when the tail names no line.
     */
    public static int startLine(String tail) {
        if (tail == null || tail.isEmpty()) return -1;
        int dash = tail.indexOf('-');
        String head = dash < 0 ? tail : tail.substring(0, dash);
        try {
            int n = Integer.parseInt(head);
            return n > 0 ? n : -1;
        } catch (NumberFormatException e) {
            return -1;
        }
    }

    /**
     * {@code {path, side, tail}}, or the anchor alone when it names no line. Read from the right:
     * a file name may hold a colon, a side and a tail never do.
     */
    public static String[] split(String anchor) {
        int tail = anchor.lastIndexOf(':');
        int side = tail < 0 ? -1 : anchor.lastIndexOf(':', tail - 1);
        if (side < 0) return new String[]{anchor};
        return new String[]{anchor.substring(0, side), anchor.substring(side + 1, tail), anchor.substring(tail + 1)};
    }

    /** True for the whole-PR anchor, which has no diff line to sit on. */
    public static boolean isGeneral(String anchor) {
        return GENERAL.equals(anchor);
    }
}
