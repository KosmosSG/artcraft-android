package com.artcraft.launcher;
import org.junit.Test;
import static org.junit.Assert.*;

public final class LauncherLayoutTest {
    @Test public void columnsRespondToWidthAndTextScale() {
        assertEquals(1,LauncherLayout.columns(390,1f));
        assertEquals(2,LauncherLayout.columns(800,1f));
        assertEquals(3,LauncherLayout.columns(1200,1f));
        assertEquals(1,LauncherLayout.columns(800,2f));
        assertEquals(2,LauncherLayout.columns(1200,1.5f));
    }
    @Test public void actionsStackOnNarrowOrLargeText() {
        assertTrue(LauncherLayout.stackActions(390,1f));
        assertTrue(LauncherLayout.stackActions(1200,1.5f));
        assertFalse(LauncherLayout.stackActions(800,1f));
    }
}
