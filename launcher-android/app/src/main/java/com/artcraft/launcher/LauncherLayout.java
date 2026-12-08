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
        // Large accessibility text must never share the version label's row with
        // an action, even if the column calculation has already widened the card.
        if(fontScale>=1.5f)return true;
        // The page has 32dp horizontal padding; each card has 8dp outer
        // margins and 24dp inner padding in MainActivity.appCard.
        float contentWidth=(widthDp-32f)/columns(widthDp,fontScale)-32f;
        return contentWidth/Math.max(1f,fontScale)<258;
    }
}
