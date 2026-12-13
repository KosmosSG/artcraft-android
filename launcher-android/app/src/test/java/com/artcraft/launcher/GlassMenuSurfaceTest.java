package com.artcraft.launcher;
import org.junit.Test;
import static org.junit.Assert.*;
public class GlassMenuSurfaceTest {
    @Test public void standardIsSafeDefault(){
        assertEquals("standard",GlassMenuSurface.normalize(null));
        assertEquals("standard",GlassMenuSurface.normalize("invalid"));
        assertEquals("Standard",GlassMenuSurface.label("standard"));
    }
    @Test public void supportedModesRemainDistinct(){
        assertEquals("regular",GlassMenuSurface.normalize("regular"));
        assertEquals("clear",GlassMenuSurface.normalize("clear"));
        assertNotEquals(GlassMenuSurface.label("clear"),GlassMenuSurface.label("regular"));
    }
}
