package com.petros.ireview;

import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

class PrDiffFileTest {

    private static PrDiffFile.Change at(String path) { return new PrDiffFile.Change(path, path); }

    @Test void theFileAtTheRootWinsOverOneOfTheSameNameDeeper() {
        var changes = List.of(at("/work/shop/docs/README.md"), at("/work/shop/README.md"));
        assertEquals(1, PrDiffFile.indexOf(changes, "/work/shop", "README.md"));
    }

    @Test void aNameThatOnlyEndsTheSameIsAnotherFile() {
        assertEquals(-1, PrDiffFile.indexOf(List.of(at("/work/shop/src/OldApi.java")), "/work/shop", "Api.java"));
    }

    @Test void aProjectOpenedOnAnotherFolderOfTheRepoStillFindsIt() {
        assertEquals(0, PrDiffFile.indexOf(List.of(at("/work/shop/svc/src/Api.java")), "/elsewhere", "src/Api.java"));
    }

    @Test void aRenamedFileIsFoundByItsOldName() {
        var changes = List.of(new PrDiffFile.Change("/work/shop/Old.java", "/work/shop/New.java"));
        assertEquals(0, PrDiffFile.indexOf(changes, "/work/shop", "Old.java"));
        assertEquals(0, PrDiffFile.indexOf(changes, "/work/shop", "New.java"));
    }

    @Test void theDriverPicksTheFileThroughThisRule() throws Exception {
        assertTrue(java.nio.file.Files.readString(java.nio.file.Path.of(
            "src/main/kotlin/com/petros/ireview/GhPrDiffDriver.kt")).contains("PrDiffFile.indexOf("));
    }
}
