package com.artcraft.launcher;

/** Responsive thresholds in dp, conservatively scaled for larger system text. */
final class LauncherLayout {
    private LauncherLayout() {}
    static int columns(int widthDp,float fontScale) {
        float scale=Math.max(1f,fontScale);
        int effective=(int)((widthDp-32)/scale);
        return effective>=1080?3:effective>=620?2:1;
    }
    static boolean stackActions(int widthDp,float fontScale) {
        return widthDp/Math.max(1f,fontScale)<480 || fontScale>=1.5f;
    }
}
