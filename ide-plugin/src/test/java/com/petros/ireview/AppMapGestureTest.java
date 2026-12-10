package com.petros.ireview;

import org.junit.jupiter.api.Test;

import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.*;

/** Tap or hold of Cmd+Shift+M, and the plugin.xml binding. */
class AppMapGestureTest {

    private static final long MS = 1_000_000L;

    @Test
    void aReleaseWithinTheTapTimeKeepsTheMapOpen() {
        var g = new AppMapActions.Gesture(0, true);
        assertFalse(g.sticky());
        assertFalse(g.released(299 * MS));
        assertTrue(g.sticky());
        assertFalse(g.released(2_000 * MS), "later releases never close a map that stays");
    }

    @Test
    void aReleaseAfterAHoldClosesTheMap() {
        var g = new AppMapActions.Gesture(0, true);
        assertTrue(g.released(301 * MS));
        assertFalse(g.sticky());
    }

    @Test
    void aMapShownWithoutAKeyStaysUntilClosed() {
        var g = new AppMapActions.Gesture(0, false);
        assertTrue(g.sticky());
        assertFalse(g.released(5_000 * MS));
    }

    @Test
    void theActionIsBoundToCmdShiftMOnBothMacKeymapsAndPromoted() throws Exception {
        String xml = Files.readString(Path.of("src/main/resources/META-INF/plugin.xml"));
        int at = xml.indexOf("id=\"" + AppMapActions.SHOW_ID + "\"");
        assertTrue(at > 0);
        String action = xml.substring(at, xml.indexOf("</action>", at));
        assertTrue(action.contains("keymap=\"Mac OS X 10.5+\" first-keystroke=\"meta shift M\""));
        assertTrue(action.contains("keymap=\"Mac OS X\"       first-keystroke=\"meta shift M\""));
        assertTrue(xml.contains("<actionPromoter implementation=\"com.petros.ireview.AppMapPromoter\"/>"));
    }

    @Test
    void repoRelativePathsUseForwardSlashesAndRefuseOutsiders() {
        assertEquals("svc/A.java", AppMapActions.repoRelative(Path.of("/w/shop"), "/w/shop/svc/A.java"));
        assertNull(AppMapActions.repoRelative(Path.of("/w/shop"), "/w/other/A.java"));
    }

    @Test
    void keysOfAnotherWindowAreNotTakenByTheMap() {
        var ours = new javax.swing.JRootPane();
        var overlay = new javax.swing.JPanel();
        var editor = new javax.swing.JTextField();
        ours.getLayeredPane().add(overlay);
        ours.getContentPane().add(editor);
        var theirs = new javax.swing.JRootPane();
        var otherEditor = new javax.swing.JTextField();
        theirs.getContentPane().add(otherEditor);

        assertTrue(AppMapActions.sameWindow(overlay, editor));
        assertFalse(AppMapActions.sameWindow(overlay, otherEditor));
        assertTrue(AppMapActions.sameWindow(overlay, null));
    }

    @Test
    void theDispatcherAsksWhoseKeyItIsBeforeAnythingElse() throws Exception {
        String src = Files.readString(Path.of("src/main/java/com/petros/ireview/AppMapActions.java"));
        assertTrue(src.contains("if (!(ev instanceof KeyEvent ke)) return false;\n        if (!sameWindow(s.overlay, ke.getComponent())) return false;"));
    }

    @Test
    void theMapClosesOnceAndWithItsProject() throws Exception {
        int[] closes = {0};
        var pane = new javax.swing.JLayeredPane();
        var overlay = new AppMapOverlay(pane,
            new AppMapOverlay.Input(null, null, "no map", null, java.util.List.of(), null), () -> closes[0]++);
        overlay.open();
        assertEquals(1, pane.getComponentCount());
        overlay.close();
        overlay.close();
        assertEquals(1, closes[0]);
        assertEquals(0, pane.getComponentCount());
        assertTrue(Files.readString(Path.of("src/main/java/com/petros/ireview/AppMapActions.java"))
            .contains("s.scope = s.overlay::close;"), "a map whose project closed must not stay the current one");
    }
}
