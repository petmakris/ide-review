package com.petros.ireview;

import com.intellij.openapi.Disposable;
import com.intellij.openapi.editor.Document;
import com.intellij.openapi.editor.event.DocumentEvent;
import com.intellij.openapi.editor.event.DocumentListener;
import com.intellij.openapi.editor.ex.DocumentEx;
import com.intellij.openapi.editor.ex.EditorEx;
import com.intellij.openapi.editor.ex.MarkupModelEx;
import com.intellij.openapi.editor.markup.RangeHighlighter;
import com.intellij.openapi.project.Project;
import org.junit.jupiter.api.Test;

import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Proxy;
import java.util.ArrayList;
import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

/** The gutter's editors and markers, on stand-ins for the IDE's own: no IDE runs here. */
class ReviewDiffExtensionTest {

    private interface Answers { Object to(String method, Object[] args); }

    /** A stand-in that answers what it is told to, and 0, false or null for the rest. */
    @SuppressWarnings("unchecked")
    private static <X> X fake(Class<X> type, Answers answers) {
        InvocationHandler h = (self, m, args) -> {
            switch (m.getName()) {
                case "equals": return self == args[0];
                case "hashCode": return System.identityHashCode(self);
                case "toString": return type.getSimpleName();
                default:
            }
            Object r = answers.to(m.getName(), args);
            if (r != null || !m.getReturnType().isPrimitive()) return r;
            if (m.getReturnType() == boolean.class) return false;
            if (m.getReturnType() == int.class) return 0;
            if (m.getReturnType() == long.class) return 0L;
            return null;
        };
        return (X) Proxy.newProxyInstance(type.getClassLoader(), new Class<?>[]{type}, h);
    }

    private static Project project(String hash) {
        return fake(Project.class, (m, a) -> m.equals("getLocationHash") ? hash : null);
    }

    private static DocumentEvent edit(Document doc) {
        return new DocumentEvent(doc) {
            @Override public int getOffset() { return 0; }
            @Override public int getOldLength() { return 0; }
            @Override public int getNewLength() { return 0; }
            @Override public CharSequence getOldFragment() { return ""; }
            @Override public CharSequence getNewFragment() { return ""; }
            @Override public long getOldTimeStamp() { return 0; }
        };
    }

    /** An editor over a document of {@link #lines} lines; {@link #live} is the markers on it. */
    private static final class FakeEditor {
        volatile int lines;
        final List<Object> live = java.util.Collections.synchronizedList(new ArrayList<>());
        final List<DocumentListener> listeners = new ArrayList<>();
        final Document doc = fake(DocumentEx.class, (m, a) -> switch (m) {
            case "getLineCount" -> lines;
            case "addDocumentListener" -> { listeners.add((DocumentListener) a[0]); yield null; }
            default -> null;
        });
        final MarkupModelEx markup = fake(MarkupModelEx.class, (m, a) -> {
            if (!m.equals("addRangeHighlighter")) return null;
            Object[] self = new Object[1];
            self[0] = fake(RangeHighlighter.class, (hm, ha) -> switch (hm) {
                case "isValid" -> true;
                case "dispose" -> { live.remove(self[0]); yield null; }
                default -> null;
            });
            live.add(self[0]);
            return self[0];
        });
        final EditorEx editor = fake(EditorEx.class, (m, a) -> switch (m) {
            case "getDocument" -> doc;
            case "getMarkupModel" -> markup;
            default -> null;
        });

        FakeEditor(int lines) { this.lines = lines; }
    }

    @Test void aThreadFindsTheEditorOfItsOwnProjectOnly() {
        Project one = project("one"), two = project("two"), three = project("three");
        FakeEditor inOne = new FakeEditor(1), inTwo = new FakeEditor(1);
        ReviewDiffExtension.attachWorkingCopy(inOne.editor, "src/Same.java", one);
        ReviewDiffExtension.attachWorkingCopy(inTwo.editor, "src/Same.java", two);

        assertSame(inOne.editor, ReviewDiffExtension.editorFor(one, "src/Same.java:R"));
        assertSame(inTwo.editor, ReviewDiffExtension.editorFor(two, "src/Same.java:R"));
        assertSame(inOne.doc, ReviewDiffExtension.sideDocumentFor(one, "src/Same.java:R"));
        assertNull(ReviewDiffExtension.editorFor(three, "src/Same.java:R"));
    }

    @Test void linesTypedIntoAnOpenDiffGetTheirMarkers() throws Exception {
        FakeEditor e = new FakeEditor(2);
        Disposable viewer = () -> {};
        ReviewDiffExtension.attachAllLines(e.editor, "R", "src/Edited.java", project("p"), viewer);
        assertEquals(2, e.live.size());

        e.lines = 5;
        assertEquals(1, e.listeners.size(), "nothing watches the document of the diff");
        e.listeners.get(0).documentChanged(edit(e.doc));

        long deadline = System.currentTimeMillis() + 5000;
        while (e.live.size() != 5 && System.currentTimeMillis() < deadline) Thread.sleep(50);
        assertEquals(5, e.live.size());
    }
}
