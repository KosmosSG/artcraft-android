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
    @Test public void sidebarAdaptsToOrientationAndFontScale() {
        assertTrue(LauncherLayout.useSidebar(1200,800,1f));
        assertFalse(LauncherLayout.useSidebar(800,1200,1f));
        assertFalse(LauncherLayout.useSidebar(1200,800,1.5f));
        assertFalse(LauncherLayout.useSidebar(990,650,1f));
        assertEquals(1015,LauncherLayout.workspaceWidth(1200,true));
        assertEquals(800,LauncherLayout.workspaceWidth(800,false));
        assertEquals(2,LauncherLayout.columns(1015,1f));
        assertEquals(3,LauncherLayout.columns(LauncherLayout.workspaceWidth(1440,true),1f));
    }
    @Test public void compactFooterProtectsTextAtLargeScale() {
        assertTrue(LauncherLayout.stackCardFooter(320,1.3f));
        assertTrue(LauncherLayout.stackCardFooter(800,2f));
        assertFalse(LauncherLayout.stackCardFooter(1015,1f));
    }
    @Test public void footerReservesCardPaddingAndAccessibilitySpace() {
        assertTrue(LauncherLayout.stackCardFooter(1200,1.5f));
        assertTrue(LauncherLayout.stackCardFooter(1440,2f));
        assertTrue(LauncherLayout.stackCardFooter(320,1f));
        assertFalse(LauncherLayout.stackCardFooter(390,1f));
        assertFalse(LauncherLayout.stackCardFooter(1015,1.25f));
        assertTrue(LauncherLayout.stackCardFooter(390,1.5f));
    }
}
