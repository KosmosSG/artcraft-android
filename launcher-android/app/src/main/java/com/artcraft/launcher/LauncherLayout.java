package com.artcraft.launcher;

/** Native tablet workspace breakpoints in dp; avoid a sidebar at enlarged font sizes. */
final class LauncherLayout {
    static final int SIDEBAR_DP=184;
    private LauncherLayout() {}
    static boolean useSidebar(int widthDp,int heightDp,float fontScale) {
        return widthDp>=1000 && widthDp>heightDp && fontScale<=1.25f;
    }
    static int workspaceWidth(int widthDp,boolean sidebar) {
        return Math.max(1,widthDp-(sidebar?SIDEBAR_DP+1:0));
    }
    static int columns(int widthDp,float fontScale) {
        int effective=(int)((widthDp-32)/Math.max(1f,fontScale));
        return effective>=990?3:effective>=620?2:1;
    }
    static boolean stackActions(int widthDp,float fontScale) {
        return widthDp/Math.max(1f,fontScale)<530 || fontScale>=1.5f;
    }
    static boolean stackCardFooter(int widthDp,float fontScale) {
        float cardWidth=(widthDp-32f)/columns(widthDp,fontScale);
        return cardWidth/Math.max(1f,fontScale)<290;
    }
}
