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
    @Test public void blurTransposesAndClampsEdges(){
        int[] source={0xff000000,0xff606060,0xff303030,0xff303030};
        int[] out=new int[4];
        GlassMenuSurface.pcBlurRows(source,out,2,2,1);
        assertArrayEquals(new int[]{0xff202020,0xff303030,0xff404040,0xff303030},out);
    }
    @Test public void singlePixelSurvivesRegularBlur(){
        int[] out=new int[1];
        GlassMenuSurface.pcBlurRows(new int[]{0xff1397ff},out,1,1,5);
        assertEquals(0xff1397ff,out[0]);
    }
}
