package com.artcraft.launcher;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.app.Dialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.content.res.Configuration;
import android.database.Cursor;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.ColorDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.view.Window;
import android.view.WindowManager;
import android.view.View;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.ImageView;
import android.widget.PopupWindow;
import android.widget.ProgressBar;
import android.widget.EditText;
import android.widget.HorizontalScrollView;
import android.text.Editable;
import android.text.TextWatcher;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.File;
import java.io.FileInputStream;
import java.security.MessageDigest;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Standalone tablet-first Craft suite dashboard. No changes to the managed apps. */
public final class MainActivity extends Activity {
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final Map<String,CatalogClient.Release> available=new HashMap<>();
    private final java.util.ArrayList<DownloadQueue.Entry> queued=new java.util.ArrayList<>();
    private SharedPreferences settings;
    private DownloadManager downloads;
    private LinearLayout root, list, filterRow;
    private EditText searchField;
    private TextView gridToggle, tableToggle, batchUpdates, batchInstalls, queueAction;
    private LinearLayout quickActions;
    private TextView workspaceTitle, sidebarDownloads;
    private boolean sidebarMode;
    private boolean initialCatalogReveal=true;
    private final Runnable searchRefresh=()->{if(!isDestroyed())updateCards();};
    private String searchQuery = "";
    private int activeFilter = 0; // 0 all, 1 installed, 2 updates, 3 not installed, 4 community
    private boolean tableView = false;
    private TextView banner, summary, downloadTitle, downloadInfo, downloadButton;
    private ProgressBar downloadProgress;
    private LinearLayout downloadPanel;
    private ScrollView scroller;
    private boolean dark,checking,checkingDownload,checkingLauncher,catalogLoaded;
    private final Set<String> activeAppLookups=new HashSet<>();
    private boolean preparingDownload, foregroundActive;
    private File readyInstall;
    private String readyPackage;
    /** UI-only poll while a system DownloadManager transfer is active. */
    private final Runnable progressPoll=new Runnable() {
        @Override public void run() {
            if(!foregroundActive || isDestroyed())return;
            updateDownloadProgress();
            if(foregroundActive && settings!=null && readyInstall==null && (settings.getLong("download_id",-1L)>0 || checkingDownload))
                ui.postDelayed(this,750);
        }
    };

    private int bg,surface,border,foreground,muted,accent,buttonFill,buttonOutline;
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        settings=getSharedPreferences("launcher",MODE_PRIVATE);
        downloads=(DownloadManager)getSystemService(DOWNLOAD_SERVICE);
        queued.addAll(DownloadQueue.decode(settings.getString("download_queue","[]")));
        dark=true; // Approved teal launcher baseline is dark by default.
        if(settings.contains("dark_theme")) dark=settings.getBoolean("dark_theme",true);
        if(state!=null) {
            activeFilter=Math.max(0,Math.min(4,state.getInt("workspace_filter",0)));
            tableView=state.getBoolean("workspace_table",false);
            searchQuery=state.getString("workspace_search","");
            officialExpanded=state.getBoolean("workspace_official",true);
            communityExpanded=state.getBoolean("workspace_community",false);
        }
        initPalette();
        buildLayout();
        if(state!=null)scroller.post(()->scroller.scrollTo(0,state.getInt("workspace_scroll",0)));
        playLauncherEntrance();
        // DownloadManager owns transfers across process death. Completion is read from
        // its query on resume and during the existing foreground-only progress poll;
        // no exported receiver or untrusted completion broadcast is necessary.
        if(settings.getBoolean("startup_check",false)) refreshCatalog();
        if(settings.getBoolean("launcher_startup_check",false)) checkLauncherUpdate(true);
    }

    @Override protected void onResume() {
        super.onResume();
        foregroundActive=true;
        reconcileInstalledDownload();
        if(root!=null) {
            updateCards(); inspectDownload(); updateDownloadProgress();
            ui.removeCallbacks(progressPoll);
            if(settings.getLong("download_id",-1L)>0 && readyInstall==null)ui.postDelayed(progressPoll,750);
        }
        // A permission change or activity recreation never launches an installer automatically.
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putInt("workspace_filter",activeFilter);
        state.putBoolean("workspace_table",tableView);
        state.putString("workspace_search",searchQuery);
        state.putBoolean("workspace_official",officialExpanded);
        state.putBoolean("workspace_community",communityExpanded);
        state.putInt("workspace_scroll",scroller==null?0:scroller.getScrollY());
    }

    @Override protected void onPause() {
        foregroundActive=false;
        ui.removeCallbacks(progressPoll);
        super.onPause();
    }

    @Override public void onBackPressed() {
        moveTaskToBack(true);
    }

    @Override protected void onDestroy() {
        ui.removeCallbacks(progressPoll);
        ui.removeCallbacks(searchRefresh);
        worker.shutdownNow();
        super.onDestroy();
    }

    private void initPalette() {
        // Accessible high-contrast charcoal palette, no blue/green surface cast.
        bg=Color.parseColor(dark?"#000000":"#F1F3F4");
        surface=Color.parseColor(dark?"#16191D":"#FFFFFF");
        border=Color.parseColor(dark?"#30363B":"#D9DFE2");
        foreground=Color.parseColor(dark?"#F7FAFA":"#1D252A");
        muted=Color.parseColor(dark?"#B4BDC6":"#52606B");
        accent=Color.parseColor(dark?"#50E0D3":"#087F75");
        buttonFill=Color.parseColor("#087F75");
        buttonOutline=Color.parseColor(dark?"#30363B":"#D9DFE2");
        getWindow().setStatusBarColor(bg);
        getWindow().setNavigationBarColor(bg);
        getWindow().getDecorView().setSystemUiVisibility(dark?0:View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR|View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
    }

    /** Visible launch transition for the launcher surface, rather than an imperceptible card-only reveal. */
    private void playLauncherEntrance() {
        if(root==null) return;
        root.setAlpha(0.72f);
        root.setTranslationY(dp(22));
        root.setScaleX(0.975f);
        root.setScaleY(0.975f);
        root.animate().alpha(1f).translationY(0f).scaleX(1f).scaleY(1f)
            .setStartDelay(40L)
            .setDuration(420L)
            .setInterpolator(new android.view.animation.DecelerateInterpolator(1.6f))
            .start();
    }

    private int dp(float n) { return (int)(n*getResources().getDisplayMetrics().density+0.5f); }
    private GradientDrawable shape(int fill,int stroke,int radius) {
        GradientDrawable d=new GradientDrawable();
        d.setColor(fill);
        d.setCornerRadius(dp(radius));
        if(stroke!=Color.TRANSPARENT) d.setStroke(dp(1),stroke);
        return d;
    }

    /** Shared icon treatment: same rounded-square gradient and lettering as ArtCraft's Ac badge. */
    private int mix(int base,int tint,float part) {
        float rest=1f-part;
        return Color.rgb(
            Math.round(Color.red(base)*rest+Color.red(tint)*part),
            Math.round(Color.green(base)*rest+Color.green(tint)*part),
            Math.round(Color.blue(base)*rest+Color.blue(tint)*part));
    }
    private TextView artCraftBadge(String letters,int diameterDp,int tint) {
        int typeSize=letters.length()>2?14:diameterDp>=50?25:20;
        TextView badge=text(letters,typeSize,Color.WHITE,true);
        badge.setTypeface(Typeface.create("sans-serif-medium",Typeface.BOLD));
        badge.setGravity(Gravity.CENTER);
        int darkStop=mix(Color.rgb(19,43,69),tint,0.44f);
        int lightStop=mix(Color.rgb(23,61,91),tint,0.88f);
        GradientDrawable background=new GradientDrawable(
            GradientDrawable.Orientation.TL_BR,new int[]{darkStop,lightStop});
        background.setCornerRadius(dp(diameterDp*0.29f));
        background.setStroke(dp(1),mix(Color.WHITE,tint,0.73f));
        badge.setBackground(background);
        return badge;
    }

    private TextView text(String value,int sp,int color,boolean bold) {
        TextView t=new TextView(this);
        t.setText(value); t.setTextColor(color); t.setTextSize(sp);
        t.setGravity(Gravity.CENTER_VERTICAL);
        t.setIncludeFontPadding(true);
        if(bold) t.setTypeface(Typeface.DEFAULT,Typeface.BOLD);
        return t;
    }
    private LinearLayout vertical() {
        LinearLayout l=new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);return l;
    }
    private LinearLayout horizontal() {
        LinearLayout l=new LinearLayout(this);
        l.setOrientation(LinearLayout.HORIZONTAL);
        l.setGravity(Gravity.CENTER_VERTICAL);return l;
    }

    /** All text controls measure their content and font scale; no fixed-height label clipping. */
    private TextView action(String label,boolean primary,int color,Runnable click) {
        TextView button=text(label,14,primary?Color.WHITE:foreground,true);
        button.setGravity(Gravity.CENTER);
        button.setMinHeight(dp(48));
        button.setPadding(dp(12),dp(8),dp(12),dp(8));
        button.setBackground(new android.graphics.drawable.RippleDrawable(
            android.content.res.ColorStateList.valueOf(dark?0x28ffffff:0x18000000),
            shape(primary?buttonFill:surface,primary?Color.TRANSPARENT:buttonOutline,8),null));
        button.setFocusable(true);
        button.setOnClickListener(v->click.run());
        return button;
    }

    private LinearLayout.LayoutParams wrapAction(float weight) {
        return new LinearLayout.LayoutParams(weight>0?0:-2,-2,weight);
    }

    private boolean compactActions() {
        return LauncherLayout.stackActions(workspaceWidth(),getResources().getConfiguration().fontScale);
    }

    private int workspaceWidth() {
        return LauncherLayout.workspaceWidth(getResources().getConfiguration().screenWidthDp,sidebarMode);
    }

    private void addResponsiveAction(LinearLayout row,TextView button,boolean first) {
        LinearLayout.LayoutParams lp=wrapAction(row.getOrientation()==LinearLayout.HORIZONTAL?1f:0f);
        if(row.getOrientation()==LinearLayout.VERTICAL){lp.width=-1;if(!first)lp.topMargin=dp(8);}
        else if(!first)lp.leftMargin=dp(8);
        row.addView(button,lp);
    }

    private void styleToggle(TextView button,boolean selected) {
        button.setTextColor(selected?Color.WHITE:muted);
        button.setBackground(new android.graphics.drawable.RippleDrawable(
            android.content.res.ColorStateList.valueOf(0x28ffffff),
            shape(selected?buttonFill:surface,selected?Color.TRANSPARENT:border,12),null));
        button.setSelected(selected);
    }

    private void buildLayout() {
        root=vertical();root.setBackgroundColor(bg);
        root.setFocusableInTouchMode(true);
        Configuration cfg=getResources().getConfiguration();
        sidebarMode=LauncherLayout.useSidebar(cfg.screenWidthDp,cfg.screenHeightDp,cfg.fontScale);
        setContentView(root);
        LinearLayout head=horizontal();
        head.setPadding(dp(18),dp(6),dp(16),dp(6));
        root.addView(head,new LinearLayout.LayoutParams(-1,-2));
        ImageView emblem=new ImageView(this);
        emblem.setImageResource(R.drawable.ac_brand_icon);
        emblem.setScaleType(ImageView.ScaleType.FIT_CENTER);
        emblem.setContentDescription("ArtCraft Ac logo");
        head.addView(emblem,new LinearLayout.LayoutParams(dp(36),dp(36)));
        LinearLayout heading=vertical();
        heading.setPadding(dp(12),0,0,0);
        head.addView(heading,new LinearLayout.LayoutParams(0,-2,1f));
        heading.addView(text("ArtCraft",20,foreground,true));
        if(getResources().getConfiguration().screenWidthDp>=600)
            heading.addView(text("Craft App Suite",11,muted,false));
        TextView refresh=text("↻",21,muted,false);
        refresh.setGravity(Gravity.CENTER);
        refresh.setContentDescription("Check for updates");
        refresh.setMinHeight(dp(48));refresh.setFocusable(true);
        refresh.setBackground(shape(Color.TRANSPARENT,Color.TRANSPARENT,8));
        head.addView(refresh,new LinearLayout.LayoutParams(dp(48),-2));
        refresh.setOnClickListener(v->refreshCatalog());
        android.widget.ImageButton menu=new android.widget.ImageButton(this);
        menu.setImageResource(R.drawable.ic_workspace_settings);
        menu.setImageTintList(android.content.res.ColorStateList.valueOf(foreground));
        menu.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
        menu.setPadding(dp(12),dp(12),dp(12),dp(12));
        menu.setMinimumHeight(dp(48));menu.setMinimumWidth(dp(48));menu.setFocusable(true);
        menu.setContentDescription("Launcher settings and more actions");
        menu.setBackground(new android.graphics.drawable.RippleDrawable(
            android.content.res.ColorStateList.valueOf(0x22808080),
            shape(Color.TRANSPARENT,Color.TRANSPARENT,8),shape(Color.WHITE,Color.TRANSPARENT,8)));
        LinearLayout.LayoutParams menuLp=new LinearLayout.LayoutParams(dp(48),dp(48));
        menuLp.leftMargin=dp(8);head.addView(menu,menuLp);
        menu.setOnClickListener(view->openMenu(menu));

        LinearLayout workspace=horizontal();workspace.setGravity(Gravity.TOP);
        root.addView(workspace,new LinearLayout.LayoutParams(-1,0,1f));
        if(sidebarMode)buildSidebar(workspace);
        LinearLayout main=vertical();
        workspace.addView(main,new LinearLayout.LayoutParams(0,-1,1f));

        scroller=new ScrollView(this);
        scroller.setFillViewport(true);scroller.setClipToPadding(false);
        main.addView(scroller,new LinearLayout.LayoutParams(-1,0,1f));
        LinearLayout page=vertical();page.setPadding(dp(16),dp(8),dp(16),dp(16));
        scroller.addView(page);
        workspaceTitle=text("Applications",24,foreground,true);
        workspaceTitle.setPadding(0,0,0,dp(2));
        page.addView(workspaceTitle,new LinearLayout.LayoutParams(-1,-2));
        summary=text("",12,muted,false);
        summary.setPadding(0,0,0,dp(10));
        page.addView(summary,new LinearLayout.LayoutParams(-1,-2));
        addCatalogToolbar(page);
        addQuickActions(page);
        list=vertical();page.addView(list);
        downloadPanel=vertical();
        downloadPanel.setPadding(dp(18),dp(12),dp(18),dp(12));
        downloadPanel.setBackground(shape(surface,border,12));
        LinearLayout.LayoutParams downloadLp=new LinearLayout.LayoutParams(-1,-2);
        downloadLp.setMargins(dp(18),0,dp(18),dp(8));
        main.addView(downloadPanel,downloadLp);
        LinearLayout downloadRow=horizontal();
        downloadPanel.addView(downloadRow,new LinearLayout.LayoutParams(-1,-2));
        LinearLayout downloadText=vertical();
        downloadRow.addView(downloadText,new LinearLayout.LayoutParams(0,-2,1f));
        downloadTitle=text("Downloading…",14,foreground,true);
        downloadInfo=text("Starting download",12,muted,false);
        downloadInfo.setPadding(0,dp(2),0,0);
        downloadText.addView(downloadTitle);
        downloadText.addView(downloadInfo);
        downloadButton=action("Cancel",false,accent,this::cancelDownload);
        LinearLayout.LayoutParams buttonLp=new LinearLayout.LayoutParams(-2,-2);
        buttonLp.setMargins(dp(8),0,0,0);
        downloadRow.addView(downloadButton,buttonLp);
        downloadProgress=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
        downloadProgress.setMax(100);
        downloadProgress.setProgressTintList(android.content.res.ColorStateList.valueOf(accent));
        LinearLayout.LayoutParams barLp=new LinearLayout.LayoutParams(-1,dp(5));
        barLp.setMargins(0,dp(10),0,0);
        downloadPanel.addView(downloadProgress,barLp);
        downloadPanel.setVisibility(View.GONE);
        banner=text("Updates are checked manually. You can enable startup checking in settings.",13,foreground,false);
        banner.setTextColor(muted);banner.setTextSize(11);
        banner.setPadding(dp(2),dp(5),dp(2),dp(5));
        LinearLayout.LayoutParams bannerLp=new LinearLayout.LayoutParams(-1,-2);
        bannerLp.setMargins(dp(16),0,dp(16),dp(4));main.addView(banner,bannerLp);
        updateCards();
        root.requestFocus();
    }

    private boolean officialExpanded = true;
    private boolean communityExpanded = false;

    private void addCatalogToolbar(LinearLayout page) {
        LinearLayout controls=horizontal();
        LinearLayout.LayoutParams controlsLp=new LinearLayout.LayoutParams(-1,-2);
        controlsLp.bottomMargin=dp(8);page.addView(controls,controlsLp);
        searchField=new EditText(this);
        searchField.setSingleLine(true);searchField.setTextSize(15);searchField.setMinHeight(dp(48));
        searchField.setTextColor(foreground);searchField.setHintTextColor(muted);
        searchField.setHint("Search apps");searchField.setContentDescription("Search apps");
        searchField.setPadding(dp(14),dp(8),dp(12),dp(8));
        searchField.setBackground(shape(surface,border,12));searchField.setText(searchQuery);
        controls.addView(searchField,new LinearLayout.LayoutParams(0,-2,1f));
        searchField.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence value,int start,int count,int after) {}
            @Override public void onTextChanged(CharSequence value,int start,int before,int count) {
                searchQuery=value==null?"":value.toString();
                if(!searchQuery.trim().isEmpty()) {
                    officialExpanded=true;communityExpanded=true;
                }
                ui.removeCallbacks(searchRefresh);ui.postDelayed(searchRefresh,100);
            }
            @Override public void afterTextChanged(Editable value) {}
        });
        gridToggle=action("▦",!tableView,accent,()->{tableView=false;updateCards();});
        gridToggle.setTextSize(21);gridToggle.setContentDescription("Grid view");
        gridToggle.setPadding(dp(8),dp(6),dp(8),dp(6));
        LinearLayout.LayoutParams toggleLp=new LinearLayout.LayoutParams(dp(48),-2);
        toggleLp.leftMargin=dp(8);controls.addView(gridToggle,toggleLp);
        tableToggle=action("☷",tableView,accent,()->{tableView=true;updateCards();});
        tableToggle.setTextSize(21);tableToggle.setContentDescription("Table view");
        tableToggle.setPadding(dp(8),dp(6),dp(8),dp(6));
        LinearLayout.LayoutParams tableLp=new LinearLayout.LayoutParams(dp(48),-2);
        tableLp.leftMargin=dp(6);controls.addView(tableToggle,tableLp);

        if(!sidebarMode) {
            HorizontalScrollView filters=new HorizontalScrollView(this);
            filters.setHorizontalScrollBarEnabled(false);
            filters.setFillViewport(false);
            LinearLayout.LayoutParams filtersLp=new LinearLayout.LayoutParams(-1,-2);
            filtersLp.bottomMargin=dp(4);page.addView(filters,filtersLp);
            filterRow=horizontal();filterRow.setGravity(Gravity.CENTER_VERTICAL);
            filters.addView(filterRow,new android.widget.FrameLayout.LayoutParams(-2,-2));
            updateFilterButtons();
        }
    }

    private void buildSidebar(LinearLayout workspace) {
        ScrollView navScroll=new ScrollView(this);
        navScroll.setFillViewport(true);
        navScroll.setBackgroundColor(dark?Color.parseColor("#101215"):Color.parseColor("#E9EDF0"));
        workspace.addView(navScroll,new LinearLayout.LayoutParams(dp(LauncherLayout.SIDEBAR_DP),-1));
        LinearLayout nav=vertical();nav.setPadding(dp(10),dp(12),dp(10),dp(12));
        navScroll.addView(nav,new ScrollView.LayoutParams(-1,-2));
        menuGroup(nav,"LIBRARY");
        filterRow=vertical();nav.addView(filterRow,new LinearLayout.LayoutParams(-1,-2));
        updateFilterButtons();
        menuDivider(nav);
        menuGroup(nav,"MANAGE");
        sidebarDownloads=navItem("Downloads",false,this::showQueue);
        nav.addView(sidebarDownloads,new LinearLayout.LayoutParams(-1,-2));
        TextView settingsItem=navItem("Settings",false,()->{});
        settingsItem.setOnClickListener(v->openMenu(settingsItem));
        nav.addView(settingsItem,new LinearLayout.LayoutParams(-1,-2));
        TextView channel=text(settings.getBoolean("preview",true)?"Stable + Preview":"Stable only",11,muted,false);
        channel.setPadding(dp(12),dp(14),dp(8),dp(6));nav.addView(channel);
        sidebarChannel=channel;
        View rule=new View(this);rule.setBackgroundColor(border);
        workspace.addView(rule,new LinearLayout.LayoutParams(dp(1),-1));
    }

    private TextView sidebarChannel;

    private TextView navItem(String label,boolean selected,Runnable click) {
        TextView item=action(label,false,accent,click);
        item.setTextColor(selected?accent:foreground);
        item.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);
        item.setTypeface(Typeface.DEFAULT,selected?Typeface.BOLD:Typeface.NORMAL);
        item.setBackground(new android.graphics.drawable.RippleDrawable(
            android.content.res.ColorStateList.valueOf(0x22808080),
            shape(selected?mix(surface,accent,dark?0.16f:0.09f):Color.TRANSPARENT,Color.TRANSPARENT,8),null));
        item.setSelected(selected);
        return item;
    }

    private void addQuickActions(LinearLayout page) {
        quickActions=compactActions()?vertical():horizontal();
        LinearLayout.LayoutParams rowLp=new LinearLayout.LayoutParams(-1,-2);
        rowLp.bottomMargin=dp(4);page.addView(quickActions,rowLp);
        batchUpdates=action("Update All",true,accent,()->reviewBatch(true));
        batchInstalls=action("Install All",false,accent,()->reviewBatch(false));
        queueAction=action("Downloads",false,accent,this::showQueue);
        // On a wide layout the actions keep their intrinsic width instead of filling the screen.
        if(quickActions.getOrientation()==LinearLayout.HORIZONTAL) {
            for(TextView item:new TextView[]{batchUpdates,batchInstalls,queueAction}) {
                LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-2,-2);
                lp.rightMargin=dp(8);quickActions.addView(item,lp);
            }
        } else {
            addResponsiveAction(quickActions,batchUpdates,true);
            addResponsiveAction(quickActions,batchInstalls,false);
            addResponsiveAction(quickActions,queueAction,false);
        }
        if(sidebarMode)queueAction.setVisibility(View.GONE);
    }

    private void updateFilterButtons() {
        if(filterRow==null)return;
        filterRow.removeAllViews();
        String[] labels={"All apps","Installed","Updates","Not installed","Community"};
        for(int i=0;i<labels.length;i++) {
            final int selected=i;
            Runnable select=()->{
                activeFilter=selected;
                if(selected==4)communityExpanded=true;
                else if(selected==1 || selected==2 || selected==3) {
                    officialExpanded=true;communityExpanded=true;
                }
                updateFilterButtons();updateCards();
                if(scroller!=null)scroller.scrollTo(0,0);
            };
            if(sidebarMode) {
                filterRow.addView(navItem(labels[i],activeFilter==i,select),new LinearLayout.LayoutParams(-1,-2));
            } else {
                LinearLayout tab=vertical();
                TextView chip=navItem(labels[i],activeFilter==i,select);
                chip.setGravity(Gravity.CENTER);
                chip.setBackground(new android.graphics.drawable.RippleDrawable(
                    android.content.res.ColorStateList.valueOf(0x22808080),
                    shape(Color.TRANSPARENT,Color.TRANSPARENT,0),null));
                tab.addView(chip,new LinearLayout.LayoutParams(-2,-2));
                View underline=new View(this);underline.setBackgroundColor(activeFilter==i?accent:border);
                tab.addView(underline,new LinearLayout.LayoutParams(-1,dp(2)));
                filterRow.addView(tab,new LinearLayout.LayoutParams(-2,-2));
            }
        }
    }

    private boolean matchesCatalog(CatalogClient.App app) {
        PackageInfo pkg=installed(app.packageName);
        CatalogClient.Release release=available.get(app.key);
        if(activeFilter==1 && pkg==null)return false;
        if(activeFilter==2 && (pkg==null || release==null ||
            ReleaseRules.compareVersions(release.version,pkg.versionName)<=0))return false;
        if(activeFilter==3 && pkg!=null)return false;
        if(activeFilter==4 && !app.community)return false;
        String needle=searchQuery.trim().toLowerCase(Locale.ROOT);
        return needle.isEmpty() || app.name.toLowerCase(Locale.ROOT).contains(needle) ||
            app.key.toLowerCase(Locale.ROOT).contains(needle) ||
            (app.repo!=null && app.repo.toLowerCase(Locale.ROOT).contains(needle));
    }

    private void updateCards() {
        if(list==null)return;
        int position=scroller==null?0:scroller.getScrollY();
        list.removeAllViews();
        int columns=LauncherLayout.columns(workspaceWidth(),getResources().getConfiguration().fontScale);
        int installedCount=0,updates=0,officialCount=0;
        java.util.ArrayList<CatalogClient.App> official=new java.util.ArrayList<>();
        java.util.ArrayList<CatalogClient.App> community=new java.util.ArrayList<>();
        for(CatalogClient.App app:CatalogClient.APPS) {
            PackageInfo pkg=installed(app.packageName);
            if(pkg!=null)installedCount++;
            CatalogClient.Release remote=available.get(app.key);
            if(pkg!=null && remote!=null && ReleaseRules.compareVersions(remote.version,pkg.versionName)>0)updates++;
            if(matchesCatalog(app)) { if(app.community)community.add(app); else official.add(app); }
            if(!app.community)officialCount++;
        }
        int communityCount=CatalogClient.APPS.length-officialCount;
        if(workspaceTitle!=null)workspaceTitle.setText(new String[]{"Applications","Installed apps","Updates","Not installed","Community"}[activeFilter]);
        summary.setText(installedCount+" of "+CatalogClient.APPS.length+" installed  ·  "+
            (checking?"Checking releases…":!catalogLoaded?"Updates not checked":updates+" updates")+"  ·  "+
            officialCount+" official / "+communityCount+" community");
        updateQueueLabels();
        if(sidebarChannel!=null)sidebarChannel.setText(settings.getBoolean("preview",true)?"Stable + Preview":"Stable only");
        if(gridToggle!=null) {
            styleToggle(gridToggle,!tableView);
            styleToggle(tableToggle,tableView);
        }
        boolean searching=!searchQuery.trim().isEmpty();
        if(activeFilter!=4 && (!official.isEmpty() || activeFilter==0 && !searching)) {
            boolean expanded=officialExpanded;
            addSectionHeader("Official ArtCraft apps",official.size(),countInstalled(official),expanded,
                ()->{officialExpanded=!officialExpanded;updateCards();});
            if(expanded) {if(tableView)addAppTable(official);else addAppGrid(official,columns);}
        }
        if(!community.isEmpty() || activeFilter==0 && !searching) {
            boolean expanded=communityExpanded;
            addSectionHeader("Community apps",community.size(),countInstalled(community),expanded,
                ()->{communityExpanded=!communityExpanded;updateCards();});
            if(expanded) {if(tableView)addAppTable(community);else addAppGrid(community,columns);}
        }
        if(official.isEmpty() && community.isEmpty())
            list.addView(text("No apps match this search or filter.",13,muted,false));
        initialCatalogReveal=false;
        if(scroller!=null)scroller.post(()->scroller.scrollTo(0,position));
    }

    /** Subtle card entrance motion, matching the reference launcher's animated reveal. */
    private void animateCatalogItem(View view,int index) {
        if(view==null) return;
        view.setAlpha(0f);
        view.setTranslationY(dp(9));
        view.animate().alpha(1f).translationY(0f)
            .setStartDelay(Math.min(index,8)*28L)
            .setDuration(220L)
            .setInterpolator(new android.view.animation.DecelerateInterpolator())
            .start();
    }

    private int countInstalled(java.util.List<CatalogClient.App> apps) {
        int count=0;
        for(CatalogClient.App app:apps)if(installed(app.packageName)!=null)count++;
        return count;
    }

    private void addAppGrid(java.util.List<CatalogClient.App> group,int columns) {
        for(int i=0;i<group.size();i+=columns) {
            LinearLayout row=horizontal(); row.setGravity(Gravity.TOP);
            list.addView(row,new LinearLayout.LayoutParams(-1,-2));
            for(int j=0;j<columns;j++) {
                int idx=i+j;
                if(idx>=group.size()) {
                    View blank=new View(this);
                    row.addView(blank,new LinearLayout.LayoutParams(0,dp(1),1f)); continue;
                }
                LinearLayout.LayoutParams cardLp=new LinearLayout.LayoutParams(0,-2,1f);
                cardLp.setMargins(dp(4),dp(3),dp(4),dp(5));
                View card=appCard(group.get(idx));
                row.addView(card,cardLp);
                if(initialCatalogReveal)animateCatalogItem(card,i+j);
            }
        }
    }

    private void addAppTable(java.util.List<CatalogClient.App> group) {
        for(CatalogClient.App app:group) {
            PackageInfo pkg=installed(app.packageName);
            CatalogClient.Release remote=available.get(app.key);
            LinearLayout row=horizontal(); row.setPadding(dp(10),dp(9),dp(8),dp(9));
            row.setBackground(shape(surface,Color.TRANSPARENT,8));
            row.setOnClickListener(v->showAppDetails(app));row.setFocusable(true);
            LinearLayout.LayoutParams rowLp=new LinearLayout.LayoutParams(-1,-2);
            rowLp.setMargins(dp(2),dp(3),dp(2),dp(3)); list.addView(row,rowLp);
            row.addView(appIcon(app),new LinearLayout.LayoutParams(dp(38),dp(38)));
            LinearLayout labels=vertical(); labels.setPadding(dp(10),0,dp(6),0);
            row.addView(labels,new LinearLayout.LayoutParams(0,-2,1f));
            labels.addView(text(app.name,14,foreground,true));
            String status=pkg==null?"Not installed":"Installed · v"+safe(pkg.versionName);
            if(remote!=null)status+=" · latest v"+remote.version;
            labels.addView(text(status,12,muted,false));
            boolean update=pkg!=null && remote!=null &&
                ReleaseRules.compareVersions(remote.version,pkg.versionName)>0;
            String label=update?"Update":(pkg!=null?"Open":"Download");
            Runnable click=update && !app.community?()->confirmDownload(app,remote):
                pkg!=null?()->openApp(app):app.community?()->openCommunityRepo(app):
                remote!=null?()->confirmDownload(app,remote):()->lookupAppRelease(app,true);
            TextView primary=action(label,update && !app.community,accent,click);
            if(compactActions()) {
                row.setOnClickListener(v->showAppDetails(app));row.setFocusable(true);
                LinearLayout outer=vertical();
                list.removeView(row);outer.addView(row,new LinearLayout.LayoutParams(-1,-2));
                outer.addView(primary,new LinearLayout.LayoutParams(-1,-2));
                list.addView(outer,rowLp);
            } else row.addView(primary,new LinearLayout.LayoutParams(-2,-2));
        }
    }

    private void addSectionHeader(String heading,int total,int installed,boolean expanded,Runnable toggle) {
        LinearLayout header=horizontal();
        header.setPadding(dp(5),0,dp(5),0);
        header.setBackground(shape(Color.TRANSPARENT,Color.TRANSPARENT,8));
        header.setFocusable(true);
        LinearLayout labels=vertical();
        header.addView(labels,new LinearLayout.LayoutParams(0,-2,1f));
        labels.addView(text(heading+"  ·  "+installed+"/"+total,13,foreground,true));
        // The entire section header is the 48dp+ interactive target; the visible
        // label and chevron advertise its action without a second accessibility stop.
        header.setMinimumHeight(dp(48));
        LinearLayout indicator=horizontal();
        indicator.setPadding(dp(10),dp(6),dp(10),dp(6));
        indicator.setMinimumHeight(dp(40));
        indicator.setBackground(shape(surface,border,8));
        indicator.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        TextView stateLabel=text(expanded?"Collapse":"Expand",12,foreground,false);
        indicator.addView(stateLabel,new LinearLayout.LayoutParams(-2,-2));
        ImageView chevron=new ImageView(this);
        chevron.setImageResource(R.drawable.ic_workspace_chevron);
        chevron.setImageTintList(android.content.res.ColorStateList.valueOf(accent));
        chevron.setRotation(expanded?90f:0f);
        LinearLayout.LayoutParams arrowLp=new LinearLayout.LayoutParams(dp(20),dp(20));
        arrowLp.leftMargin=dp(6);indicator.addView(chevron,arrowLp);
        header.addView(indicator,new LinearLayout.LayoutParams(-2,-2));
        header.setContentDescription(heading+", "+installed+" of "+total+" installed, "+(expanded?"expanded, collapse":"collapsed, expand"));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
        lp.setMargins(dp(3),dp(6),dp(3),0);
        list.addView(header,lp);
        header.setOnClickListener(v->toggle.run());
    }

    private void addAppGrid(boolean community,int columns) {
        java.util.ArrayList<CatalogClient.App> group=new java.util.ArrayList<>();
        for(CatalogClient.App app:CatalogClient.APPS)if(app.community==community)group.add(app);
        for(int i=0;i<group.size();i+=columns) {
            LinearLayout row=horizontal();
            row.setGravity(Gravity.TOP);
            list.addView(row,new LinearLayout.LayoutParams(-1,-2));
            for(int j=0;j<columns;j++) {
                int idx=i+j;
                if(idx>=group.size()) {
                    View blank=new View(this);
                    row.addView(blank,new LinearLayout.LayoutParams(0,dp(1),1f));
                    continue;
                }
                LinearLayout.LayoutParams cardLp=new LinearLayout.LayoutParams(0,-2,1f);
                cardLp.setMargins(dp(4),dp(4),dp(4),dp(8));
                row.addView(appCard(group.get(idx)),cardLp);
            }
        }
    }

    /**
     * Use the installed app's actual Android launcher artwork, including adaptive
     * or illustrative icons, instead of approximating it with colored initials.
     * Keep the Ac-style placeholder only when an app has no accessible icon.
     */
    private View appIcon(CatalogClient.App app) {
        try {
            android.graphics.drawable.Drawable actual =
                getPackageManager().getApplicationIcon(app.packageName);
            if (actual != null) {
                ImageView icon = new ImageView(this);
                icon.setImageDrawable(actual);
                icon.setScaleType(ImageView.ScaleType.FIT_CENTER);
                icon.setContentDescription(app.name + " app icon");
                return icon;
            }
        } catch (PackageManager.NameNotFoundException | SecurityException ignored) {
            // App not installed, package not visible or icon inaccessible.
        }
        return artCraftBadge(app.letters,46,app.accent);
    }

    private View appCard(CatalogClient.App app) {
        PackageInfo installed=installed(app.packageName);
        CatalogClient.Release remote=available.get(app.key);
        boolean needsUpdate=installed!=null && remote!=null && !app.community &&
            ReleaseRules.compareVersions(remote.version,installed.versionName)>0;
        LinearLayout card=vertical();
        card.setPadding(dp(12),dp(10),dp(12),dp(10));
        card.setBackground(shape(surface,border,10));
        card.setClickable(true);card.setFocusable(true);
        card.setOnClickListener(v->showAppDetails(app));
        card.setOnLongClickListener(v->{showAppDetails(app);return true;});
        LinearLayout row=horizontal();card.addView(row,new LinearLayout.LayoutParams(-1,-2));
        row.addView(appIcon(app),new LinearLayout.LayoutParams(dp(38),dp(38)));
        LinearLayout title=vertical();title.setPadding(dp(9),0,dp(4),0);
        row.addView(title,new LinearLayout.LayoutParams(0,-2,1f));
        title.addView(text(app.name,14,foreground,true));
        String status=needsUpdate?"Update available":installed!=null?
            (remote!=null?"Installed":"Installed · release unknown"):
            app.community?"Community project":"Not installed";
        title.addView(text(status,11,needsUpdate?accent:muted,false));
        TextView info=action("⋯",false,accent,()->showAppDetails(app));
        info.setTextSize(20);info.setPadding(0,0,0,0);
        info.setBackground(shape(Color.TRANSPARENT,Color.TRANSPARENT,8));
        info.setContentDescription(app.name+" details");
        row.addView(info,new LinearLayout.LayoutParams(dp(48),-2));

        String versionLine;
        if(installed!=null)versionLine="v"+safe(installed.versionName)+(needsUpdate?"  →  v"+remote.version:"");
        else if(remote!=null)versionLine=(remote.preview?"Preview ":"Release ")+"v"+remote.version;
        else versionLine=app.community?"Explore repository":catalogLoaded?"No verified release":"Check releases";
        TextView version=text(versionLine,11,muted,false);
        version.setPadding(0,dp(2),0,dp(2));
        String label=needsUpdate?"Update":installed!=null?"Open":app.community?"Repository":"Download";
        Runnable onPrimary;
        if(needsUpdate)onPrimary=()->confirmDownload(app,remote);
        else if(installed!=null)onPrimary=()->openApp(app);
        else if(app.community)onPrimary=()->openCommunityRepo(app);
        else if(remote!=null)onPrimary=()->confirmDownload(app,remote);
        else onPrimary=()->lookupAppRelease(app,true);
        TextView primary=action(label,needsUpdate,accent,onPrimary);
        LinearLayout footer=horizontal();
        // Keep labels and primary action independent; stack at narrow widths or enlarged text.
        if(LauncherLayout.stackCardFooter(workspaceWidth(),getResources().getConfiguration().fontScale)) {
            card.addView(version,new LinearLayout.LayoutParams(-1,-2));
            card.addView(primary,new LinearLayout.LayoutParams(-1,-2));
        } else {
            footer.addView(version,new LinearLayout.LayoutParams(0,-2,1f));
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-2,-2);lp.leftMargin=dp(6);
            footer.addView(primary,lp);card.addView(footer,new LinearLayout.LayoutParams(-1,-2));
        }
        return card;
    }

    private PackageInfo installed(String name) {
        try {
            int flags=Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES;
            return getPackageManager().getPackageInfo(name,flags);
        } catch(PackageManager.NameNotFoundException e) {return null;}
    }
    private String safe(String s) { return s==null?"unknown":s; }

    private void openApp(CatalogClient.App app) {
        Intent intent=getPackageManager().getLaunchIntentForPackage(app.packageName);
        if(intent==null) {notice("Installed app has no launchable activity");return;}
        try { startActivity(intent); }
        catch(Exception e) {notice("Unable to launch "+app.name);}
    }
    /** Open the community project's canonical source repository. */
    private void openCommunityRepo(CatalogClient.App app) {
        if(app.repo==null || !app.repo.matches("[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")) {
            notice("Community project link is unavailable");
            return;
        }
        startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse("https://github.com/"+app.repo)));
    }

    private void openUrl(String url) {
        if(url==null || !url.startsWith("https://github.com/KosmosSG/artcraft-android/releases/")) {
            openReleases();return;
        }
        startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(url)));
    }
    private void openReleases() {
        startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse("https://github.com/KosmosSG/artcraft-android/releases")));
    }

    /** App-specific website section, never the unrelated repository-wide releases page. */
    private void openAppDownloads(CatalogClient.App app) {
        Uri uri=Uri.parse("https://kosmossg.github.io/artcraft-android/#"+app.key);
        startActivity(new Intent(Intent.ACTION_VIEW,uri));
    }

    /**
     * When an app is missing, load its published release on demand.
     * The default startup setting is manual, so a missing cached catalog
     * must not disable Download or route to the unrelated all-app page.
     */
    private void lookupAppRelease(CatalogClient.App app,boolean download) {
        if(!activeAppLookups.add(app.key)) {
            notice("Already checking "+app.name+" releases…");return;
        }
        notice("Finding official "+app.name+" APK…");
        final boolean includePreviews=settings.getBoolean("preview",true);
        worker.execute(()->{
            try {
                Map<String,CatalogClient.Release> found=CatalogClient.fetch(includePreviews);
                ui.post(()->{
                    activeAppLookups.remove(app.key);
                    if(isDestroyed() || !foregroundActive)return;
                    if(includePreviews!=settings.getBoolean("preview",true)){refreshCatalog();return;}
                    available.clear();available.putAll(found);
                    catalogLoaded=true;
                    updateCards();
                    CatalogClient.Release release=found.get(app.key);
                    if(release!=null) {
                        if(download)confirmDownload(app,release);
                        else openUrl(release.notesUrl);
                    } else showAppDownloadFallback(app,false);
                });
            } catch(Exception e) {
                ui.post(()->{
                    activeAppLookups.remove(app.key);
                    notice(app.name+" release lookup unavailable: "+e.getMessage());
                    showAppDownloadFallback(app,true);
                });
            }
        });
    }

    private void showAppDownloadFallback(CatalogClient.App app,boolean offline) {
        String message=offline
            ?"The release check could not finish. Open the "+app.name+
              " section on the ArtCraft downloads website instead?"
            :"No APK passed the release filename and SHA-256 checks for "+
              app.name+" on the selected channel. You can still browse "+
              app.name+"'s published downloads.";
        launcherAlert().setTitle(app.name+" downloads")
            .setMessage(message).setNegativeButton("Cancel",null)
            .setPositiveButton("Browse "+app.name,(d,w)->openAppDownloads(app)).show();
    }

    /**
     * Match the overflow to the active app theme.
     * PopupMenu inherits a platform-specific theme, so it could not reliably
     * honor the requested black menu on HONOR/MagicOS.
     */
    private void openMenu(View anchor) {
        final String glassMode=appearance();
        final boolean glass=!glassMode.equals("standard");
        LinearLayout content=vertical();
        content.setPadding(dp(7),dp(7),dp(7),dp(7));
        content.setTag(glass);
        content.setBackground(glass?null:shape(bg,border,16));

        ScrollView scroll=new ScrollView(this);
        scroll.setVerticalScrollBarEnabled(false);
        scroll.setFillViewport(true);
        scroll.addView(content);

        int maxWidth=(int)(getResources().getDisplayMetrics().widthPixels/dp(1));
        int menuWidth=Math.min(308,Math.max(210,maxWidth-32));
        int menuHeight=Math.max(dp(96),Math.min(dp(560),
            getResources().getDisplayMetrics().heightPixels-dp(120)));
        View popupContent=scroll;
        if(glass){
            android.widget.FrameLayout frame=new android.widget.FrameLayout(this);
            frame.addView(scroll,new android.widget.FrameLayout.LayoutParams(-1,-1));
            new GlassMenuSurface(this,glassMode,dark).attach(frame,null);
            frame.setClipToOutline(true);
            popupContent=frame;
        }
        PopupWindow popup=new PopupWindow(popupContent,dp(menuWidth),menuHeight,true);
        popup.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        popup.setOutsideTouchable(true);
        popup.setElevation(dp(16));
        popup.setAnimationStyle(android.R.style.Animation_Dialog);

        menuGroup(content,"UPDATES");
        menuItem(content,popup,"Check App Updates",true,this::refreshCatalog);
        menuItem(content,popup,"Check Launcher Update",true,()->checkLauncherUpdate(false));
        menuItem(content,popup,"Update All",false,()->reviewBatch(true));
        menuItem(content,popup,"Install All",false,()->reviewBatch(false));
        menuItem(content,popup,"Download Queue ("+queued.size()+")",false,this::showQueue);
        menuItem(content,popup,"Downloads",false,()->{
            updateDownloadProgress();
            if(downloadPanel.getVisibility()==View.GONE)
                notice("No active downloads. Select Install or Update on an app card.");
        });
        menuDivider(content);

        menuGroup(content,"PREFERENCES");
        menuItem(content,popup,"Suite startup checks: "+
            (settings.getBoolean("startup_check",false)?"ON":"OFF"),false,()->{
            boolean next=!settings.getBoolean("startup_check",false);
            settings.edit().putBoolean("startup_check",next).apply();
            notice("Suite startup update checks "+(next?"enabled":"disabled"));
        });
        menuItem(content,popup,"Launcher startup checks: "+
            (settings.getBoolean("launcher_startup_check",false)?"ON":"OFF"),false,()->{
            boolean next=!settings.getBoolean("launcher_startup_check",false);
            settings.edit().putBoolean("launcher_startup_check",next).apply();
            notice("Launcher startup update checks "+(next?"enabled":"disabled"));
        });
        menuItem(content,popup,"Channel: "+
            (settings.getBoolean("preview",true)?"Stable + Preview":"Stable only"),
            false,()->{
            settings.edit().putBoolean("preview",!settings.getBoolean("preview",true)).apply();
            available.clear();catalogLoaded=false;updateCards();
            refreshCatalog();
        });
        menuItem(content,popup,"Theme: "+(dark?"Dark":"Light"),false,()->{
            settings.edit().putBoolean("dark_theme",!dark).apply();recreate();
        });
        menuDivider(content);

        menuGroup(content,"MENU & DIALOG APPEARANCE");
        for(String mode:new String[]{"standard","regular","clear"}) {
            String label=GlassMenuSurface.label(mode);
            menuItem(content,popup,(mode.equals(glassMode)?"✓  ":"     ")+label,
                mode.equals(glassMode),()->{
                    settings.edit().putString("menu_glass_mode",mode).apply();
                    if(anchor.isAttachedToWindow())anchor.post(()->openMenu(anchor));
                });
        }
        menuDivider(content);
        menuGroup(content,"MORE");
        menuItem(content,popup,"GitHub Releases",false,this::openReleases);
        menuItem(content,popup,"About ArtCraft Launcher",false,()->{
            launcherAlert()
                .setTitle("ArtCraft Android Launcher")
                .setMessage("v0.1.0-android.16  •  Liquid Glass candidate\\n\\n"+
                    "Standalone hub for ArtCraft and community projects. APK installs require your approval. "+
                    "Published launcher updates must use a compatible signing certificate.")
                .setPositiveButton("OK",null).show();
        });
        // Animate the popup itself, then reveal each menu row in a short stagger.
        if(!glass){
            scroll.setAlpha(0f);
            scroll.setScaleX(0.96f);scroll.setScaleY(0.96f);
            scroll.setTranslationY(-dp(8));
        }
        popup.showAsDropDown(anchor,0,dp(5),anchor.getWidth()>dp(100)?Gravity.START:Gravity.END);
        if(!glass){
            scroll.animate().alpha(1f).scaleX(1f).scaleY(1f).translationY(0f)
                .setDuration(230L).setInterpolator(new android.view.animation.DecelerateInterpolator(1.4f)).start();
            for(int i=0;i<content.getChildCount();i++) {
                View item=content.getChildAt(i);
                item.setAlpha(0f);item.setTranslationY(-dp(5));
                item.animate().alpha(1f).translationY(0f).setStartDelay(24L*i)
                    .setDuration(190L).setInterpolator(new android.view.animation.DecelerateInterpolator()).start();
            }
        }
    }

    /**
     * App selection surface inspired by Mostafa v0.7.0's sliding details drawer.
     * It is opened by selecting a card or its Details/Info action.
     */
    private void showAppDetails(CatalogClient.App app) {
        PackageInfo pkg=installed(app.packageName);
        CatalogClient.Release remote=available.get(app.key);
        Dialog dialog=new Dialog(this);
        LinearLayout panel=vertical();
        panel.setPadding(dp(22),dp(20),dp(22),dp(22));
        if("standard".equals(appearance())) panel.setBackground(shape(surface,border,20));

        LinearLayout heading=horizontal();
        heading.setGravity(Gravity.CENTER_VERTICAL);
        heading.addView(appIcon(app),new LinearLayout.LayoutParams(dp(52),dp(52)));
        LinearLayout names=vertical();
        names.setPadding(dp(14),0,0,0);
        names.addView(text(app.name,20,foreground,true));
        String status=pkg==null?"Not installed":"Installed · v"+safe(pkg.versionName);
        if(remote!=null)status+=" · latest v"+remote.version;
        names.addView(text(status,12,muted,false));
        heading.addView(names,new LinearLayout.LayoutParams(0,-2,1f));
        TextView close=text("×",28,muted,false);
        close.setGravity(Gravity.CENTER);
        close.setMinHeight(dp(48));close.setContentDescription("Close details");close.setFocusable(true);
        heading.addView(close,new LinearLayout.LayoutParams(dp(48),-2));
        close.setOnClickListener(v->dialog.dismiss());
        panel.addView(heading);

        View rule=new View(this);
        rule.setBackgroundColor(border);
        LinearLayout.LayoutParams ruleLp=new LinearLayout.LayoutParams(-1,dp(1));
        ruleLp.setMargins(0,dp(18),0,dp(14));
        panel.addView(rule,ruleLp);

        String description=app.community
            ?"Community project · "+(app.repo==null?"Repository unavailable":app.repo)
            :remote==null?"ArtCraft suite application. Check its published release information for version and availability."
            :(remote.preview?"Preview release":"Published release")+" · v"+remote.version;
        TextView summary=text(description,13,muted,false);
        summary.setPadding(0,0,0,dp(18));
        panel.addView(summary);

        LinearLayout actions=compactActions()?vertical():horizontal();
        boolean update=pkg!=null && remote!=null && !app.community &&
            ReleaseRules.compareVersions(remote.version,pkg.versionName)>0;
        String primaryLabel=update?"Update":pkg!=null?"Open":(remote!=null?"Download":"Check releases");
        Runnable primaryAction=update?()->confirmDownload(app,remote):pkg!=null?()->openApp(app):app.community?()->openCommunityRepo(app):
            remote!=null?()->confirmDownload(app,remote):()->lookupAppRelease(app,true);
        TextView primary=action(primaryLabel,true,accent,()->{dialog.dismiss();primaryAction.run();});
        addResponsiveAction(actions,primary,true);
        TextView secondary=action(app.community?"Repository":"Release notes",false,accent,()->{
            dialog.dismiss();
            if(app.community)openCommunityRepo(app);
            else if(remote!=null)openUrl(remote.notesUrl);
            else lookupAppRelease(app,false);
        });
        addResponsiveAction(actions,secondary,false);
        panel.addView(actions);

        ScrollView detailsScroll=new ScrollView(this);
        detailsScroll.setFillViewport(false);detailsScroll.addView(panel);
        dialog.setContentView(detailsScroll);
        dialog.setOnShowListener(d->panel.post(()->panel.animate().alpha(1f).translationY(0f)
            .scaleX(1f).scaleY(1f).setDuration(280L)
            .setInterpolator(new android.view.animation.DecelerateInterpolator(1.35f)).start()));
        panel.setAlpha(0f);
        panel.setTranslationY(dp(42));
        panel.setScaleX(0.985f);panel.setScaleY(0.985f);
        dialog.show();
        Window window=dialog.getWindow();
        if(window!=null) {
            window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            styleWindow(window);
            window.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            window.setGravity(Gravity.BOTTOM|Gravity.CENTER_HORIZONTAL);
            window.setLayout(Math.min(getResources().getDisplayMetrics().widthPixels-dp(28),dp(640)),
                Math.min(getResources().getDisplayMetrics().heightPixels-dp(80),
                    Math.max(dp(280),panel.getMeasuredHeight()+dp(32))));
            WindowManager.LayoutParams params=window.getAttributes();
            params.dimAmount=0.42f;window.setAttributes(params);
        }
    }

    private void menuGroup(LinearLayout content,String label) {
        TextView heading=text(label,10,Boolean.TRUE.equals(content.getTag())?(dark?0xffd5d8dd:0xff41474d):muted,true);
        heading.setPadding(dp(15),dp(9),dp(12),dp(4));
        content.addView(heading,new LinearLayout.LayoutParams(-1,-2));
    }

    private void menuDivider(LinearLayout content) {
        View line=new View(this);
        line.setBackgroundColor(Boolean.TRUE.equals(content.getTag())?(dark?0x32ffffff:0x30000000):border);
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,dp(1));
        lp.setMargins(dp(11),dp(7),dp(11),dp(7));
        content.addView(line,lp);
    }

    private void menuItem(LinearLayout content,PopupWindow popup,String title,
                          boolean highlighted,Runnable onSelect) {
        boolean glass=Boolean.TRUE.equals(content.getTag());
        TextView item=text(title,14,glass?(dark?0xfffafbfc:0xff14171a):foreground,glass&&highlighted);
        item.setMinHeight(dp(46));
        item.setPadding(dp(15),dp(10),dp(10),dp(10));
        item.setGravity(Gravity.CENTER_VERTICAL);
        if(glass){
            android.graphics.drawable.StateListDrawable states=new android.graphics.drawable.StateListDrawable();
            states.addState(new int[]{android.R.attr.state_focused},shape(dark?0x28ffffff:0x19000000,dark?0x80ffffff:0x68000000,10));
            states.addState(new int[]{android.R.attr.state_hovered},shape(dark?0x22ffffff:0x14000000,Color.TRANSPARENT,10));
            states.addState(new int[]{},shape(Color.TRANSPARENT,Color.TRANSPARENT,10));
            item.setBackground(new android.graphics.drawable.RippleDrawable(
                android.content.res.ColorStateList.valueOf(dark?0x35ffffff:0x20000000),
                states,shape(Color.WHITE,Color.TRANSPARENT,10)));
        }else{
            item.setBackground(new android.graphics.drawable.RippleDrawable(
                android.content.res.ColorStateList.valueOf(dark?0x28ffffff:0x18000000),
                shape(highlighted?(dark?0x14f2f1ee:0x12101014):Color.TRANSPARENT,Color.TRANSPARENT,10),null));
        }
        item.setFocusable(true);
        item.setOnClickListener(view->{popup.dismiss();onSelect.run();});
        content.addView(item,new LinearLayout.LayoutParams(-1,-2));
    }

    private void refreshCatalog() {
        if(checking) return;
        checking=true;
        notice("Checking published ArtCraft releases…");
        updateCards();
        final boolean includePreviews=settings.getBoolean("preview",true);
        worker.execute(()->{
            try {
                Map<String,CatalogClient.Release> result=CatalogClient.fetch(includePreviews);
                ui.post(()->{
                    checking=false;
                    if(isDestroyed())return;
                    if(includePreviews!=settings.getBoolean("preview",true)){refreshCatalog();return;}
                    catalogLoaded=true;
                    available.clear();available.putAll(result);
                    updateCards();notice("Found matching releases for "+result.size()+" apps");
                });
            } catch(Exception e) {
                ui.post(()->{checking=false;updateCards();notice("Update check unavailable: "+e.getMessage());});
            }
        });
    }

    private void checkLauncherUpdate(boolean startup) {
        // The side-by-side TEST package cannot receive production launcher updates.
        if(getPackageName().endsWith(".test")) {
            if(!startup)notice("Launcher self-update is disabled in the parallel TEST app");
            return;
        }
        if(checkingLauncher)return;
        checkingLauncher=true;
        if(!startup)notice("Checking published launcher updates…");
        final boolean preview=settings.getBoolean("preview",true);
        worker.execute(()->{
            try {
                CatalogClient.Release latest=CatalogClient.fetchLauncher(preview);
                ui.post(()->{
                    checkingLauncher=false;
                    PackageInfo installed=installed(getPackageName());
                    String current=installed==null?null:installed.versionName;
                    if(latest==null) {
                        if(!startup)notice("No eligible signed launcher release found on GitHub.");
                    } else if(current==null ||
                        ReleaseRules.compareVersions(latest.version,current)<=0) {
                        if(!startup)notice("ArtCraft Launcher is up to date.");
                    } else {
                        showLauncherUpdate(latest,current);
                    }
                });
            } catch(Exception e) {
                ui.post(()->{
                    checkingLauncher=false;
                    if(!startup)notice("Launcher update check unavailable: "+e.getMessage());
                });
            }
        });
    }

    private void showLauncherUpdate(CatalogClient.Release release,String installedVersion) {
        String summary="Installed: v"+installedVersion+
            "\\nAvailable: v"+release.version+
            (release.preview?" (Preview)":" (Stable)")+
            "\\n\\nDownload only from official KosmosSG GitHub Releases. The update must have the same signing certificate and an increasing Android versionCode. Disposable test APKs cannot update each other unless signing identities match.";
        launcherAlert().setTitle("ArtCraft Launcher Update")
            .setMessage(summary).setNegativeButton("Not now",null)
            .setNeutralButton("Release details",(d,w)->openUrl(release.notesUrl))
            .setPositiveButton("Download",(d,w)->startLauncherDownload(release)).show();
    }

    private void startLauncherDownload(CatalogClient.Release release) {
        if(downloadBusy() || !queued.isEmpty()) {
            notice("Finish the current download queue first.");return;
        }
        preparingDownload=true;
        notice("Verifying launcher release checksum…");
        worker.execute(()->{
            try {
                CatalogClient.Release exact=CatalogClient.fetchExact(null,release.tag,release.preview);
                if(!CatalogClient.sameAsset(release,exact))throw new IllegalStateException("Release changed; review again");
                String hash=CatalogClient.expectedSha256(exact);
                ui.post(()->{preparingDownload=false;enqueueDownload("ArtCraft Launcher",getPackageName(),
                    "launcher",exact,hash);});
            } catch(Exception e) {
                ui.post(()->{preparingDownload=false;notice("Launcher release rejected: "+e.getMessage());});
            }
        });
    }

    private void confirmDownload(CatalogClient.App app,CatalogClient.Release release) {
        if(downloadBusy()) {
            notice("Finish or cancel the current download first, or use Download Queue.");return;
        }
        PackageInfo installed=installed(app.packageName);
        if(installed!=null && ReleaseRules.compareVersions(release.version,installed.versionName)<=0) {
            notice("No strictly newer release detected; browse release details");openUrl(release.notesUrl);return;
        }
        String msg=(installed==null?"Install ":"Update ")+app.name+" v"+release.version+"?"+
            "\n\nFrom KosmosSG GitHub Releases"+(release.preview?" (Preview channel)":" (Stable channel)")+
            "\n\nThe launcher verifies SHA-256, app package, versionCode and signing compatibility before asking Android to install. No silent changes.";
        launcherAlert().setTitle("Review APK download")
            .setMessage(msg).setNegativeButton("Cancel",null)
            .setPositiveButton("Download APK",(d,w)->startDownload(app,release)).show();
    }

    private void startDownload(CatalogClient.App app,CatalogClient.Release release) {
        if(downloadBusy()) {notice("Another download is active.");return;}
        if(app.community || (installed(app.packageName)==null && TrustedSigners.forPackage(this,app.packageName)==null)) {
            notice("Fresh install blocked: publisher certificate is not yet independently verified.");
            return;
        }
        preparingDownload=true;
        notice("Verifying published checksum for "+app.name+"…");
        worker.execute(()->{
            try {
                CatalogClient.Release exact=CatalogClient.fetchExact(app,release.tag,release.preview);
                if(!CatalogClient.sameAsset(release,exact))throw new IllegalStateException("Release changed; review again");
                String sha=CatalogClient.expectedSha256(exact);
                ui.post(()->{preparingDownload=false;enqueue(app,exact,sha);});
            } catch(Exception e) {
                ui.post(()->{preparingDownload=false;notice("Cannot verify "+app.name+" release: "+e.getMessage());});
            }
        });
    }

    private void enqueue(CatalogClient.App app,CatalogClient.Release release,String sha) {
        enqueueDownload(app.name,app.packageName,app.key,release,sha);
    }

    private void enqueueDownload(String appName,String packageName,String appKey,
                                 CatalogClient.Release release,String sha) {
        if(isDestroyed() || !foregroundActive || downloadBusy()) {notice("Return to the launcher and retry the selected download.");return;}
        if(release.preview && !settings.getBoolean("preview",true)) {notice("Preview channel is disabled.");return;}
        try {
            if(!release.apkUrl.equals(CatalogClient.DOWNLOAD_PREFIX+release.tag+"/"+release.filename))
                throw new IllegalStateException("Unexpected GitHub asset URL");
            File directory=getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
            if(directory==null) throw new IllegalStateException("Storage unavailable");
            if(!sha.equals(release.digest) || !sha.matches("[0-9a-f]{64}")) throw new IllegalStateException("Invalid checksum");
            if(directory.getUsableSpace()<release.size || getFilesDir().getUsableSpace()<release.size*2)
                throw new IllegalStateException("Insufficient download or verification storage");
            String filename="ArtCraft-"+appKey+"-"+release.version+"-"+sha.toLowerCase(Locale.ROOT)+".apk";
            File local=new File(directory,filename);
            if(local.exists() && !local.delete()) throw new IllegalStateException("Old APK could not be replaced");
            DownloadManager.Request request=new DownloadManager.Request(Uri.parse(release.apkUrl));
            request.setTitle(appName+" v"+release.version);
            request.setDescription("ArtCraft Launcher – verified GitHub release");
            request.setAllowedOverMetered(true);
            request.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            request.setDestinationInExternalFilesDir(this,Environment.DIRECTORY_DOWNLOADS,filename);
            java.util.ArrayList<DownloadQueue.Entry> remaining=new java.util.ArrayList<>(queued);
            remaining.removeIf(e->e.key.equals(appKey) && e.tag.equals(release.tag) && e.digest.equals(sha));
            long id=downloads.enqueue(request);
            if(!settings.edit().putString("download_queue",DownloadQueue.encode(remaining))
                .putLong("download_id",id).putString("download_file",filename)
                .putString("download_sha",sha).putString("download_package",packageName)
                .putString("download_version",release.version).putLong("download_size",release.size)
                .putBoolean("download_preview",release.preview).commit()) {
                downloads.remove(id);
                throw new IllegalStateException("Unable to persist download record");
            }
            queued.clear();queued.addAll(remaining);
            notice("Downloading "+appName+" inside ArtCraft Launcher…");
            updateDownloadProgress();
            ui.removeCallbacks(progressPoll);
            ui.postDelayed(progressPoll,750);
        } catch(Exception e) {notice("Download failed to start: "+e.getMessage());}
    }

    private void inspectDownload() {
        if(isDestroyed() || checkingDownload || readyInstall!=null || downloads==null || settings==null)return;
        long id=settings.getLong("download_id",-1);
        if(id<=0)return;
        int status;
        try(Cursor c=downloads.query(new DownloadManager.Query().setFilterById(id))) {
            if(c==null || !c.moveToFirst()) {
                clearPending();updateDownloadProgress();notice("Download record expired. Select the app to retry.");return;
            }
            status=c.getInt(c.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS));
        } catch(Exception e) {return;}
        if(status==DownloadManager.STATUS_FAILED) {
            try {downloads.remove(id);} catch(Exception ignored) {}
            clearPending();updateDownloadProgress();
            notice("APK download failed; please try again");return;
        }
        if(status!=DownloadManager.STATUS_SUCCESSFUL)return;
        checkingDownload=true;
        updateDownloadProgress();
        String filename=settings.getString("download_file","");
        String sha=settings.getString("download_sha","");
        String pkg=settings.getString("download_package","");
        String version=settings.getString("download_version","");
        long size=settings.getLong("download_size",-1);
        // Keep the active DownloadManager ID and verification metadata across recreation.
        worker.execute(()->{
            try {
                File folder=getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
                if(folder==null || !filename.matches("ArtCraft-[A-Za-z0-9.-]+\\.apk"))
                    throw new IllegalStateException("Invalid download location");
                File file=new File(folder,filename);
                if(!file.getCanonicalFile().getParentFile().equals(folder.getCanonicalFile()))
                    throw new IllegalStateException("APK path mismatch");
                if(!file.isFile() || file.length()!=size || size<=0 || size>CatalogClient.MAX_APK_BYTES)
                    throw new IllegalStateException("Downloaded APK size differs from release");
                String calculated=sha256(file);
                if(!calculated.equalsIgnoreCase(sha)) throw new IllegalStateException("APK SHA-256 does not match release");
                checkApkIdentity(file,pkg,version);
                ui.post(()->{
                    checkingDownload=false;
                    if(isDestroyed() || settings.getLong("download_id",-1L)!=id)return;
                    readyInstall=file;readyPackage=pkg;
                    updateDownloadProgress();
                    notice("Download verified. Tap Install inside the launcher to continue.");
                });
            } catch(Exception e) {
                ui.post(()->{
                    checkingDownload=false;
                    if(settings.getLong("download_id",-1L)==id) {
                        try { downloads.remove(id); } catch(Exception ignored) {}
                        clearPending();
                    }
                    updateDownloadProgress();notice("APK rejected: "+e.getMessage());
                });
            }
        });
    }

    private void setDownloadButton(String label,Runnable click) {
        if(downloadButton==null)return;
        downloadButton.setText(label);
        downloadButton.setOnClickListener(v->click.run());
    }

    private void updateQueueLabels() {
        String label=queued.isEmpty()?"Downloads":"Downloads ("+queued.size()+")";
        if(queueAction!=null)queueAction.setText(label);
        if(sidebarDownloads!=null)sidebarDownloads.setText(label);
    }

    private void updateDownloadProgress() {
        if(downloadPanel==null || settings==null || downloads==null)return;
        updateQueueLabels();
        long id=settings.getLong("download_id",-1L);
        if(id<=0 || checkingDownload || readyInstall!=null) {
            if(checkingDownload) {
                downloadPanel.setVisibility(View.VISIBLE);
                downloadTitle.setText("Verifying downloaded APK");
                downloadInfo.setText("Checking SHA-256, package, version and signing certificate…");
                downloadProgress.setIndeterminate(true);
                downloadButton.setVisibility(View.GONE);
            } else if(readyInstall!=null) {
                downloadPanel.setVisibility(View.VISIBLE);
                downloadTitle.setText("APK verified — ready to install");
                downloadInfo.setText(settings.getString("download_package","").replace("com.artcraft.","")+
                    " · v"+settings.getString("download_version",""));
                downloadProgress.setIndeterminate(false);
                downloadProgress.setProgress(100);
                downloadButton.setVisibility(View.VISIBLE);
                setDownloadButton("Install",()->{
                    if(readyInstall!=null)offerInstaller(readyInstall,readyPackage);
                });
            } else if(preparingDownload) {
                downloadPanel.setVisibility(View.VISIBLE);
                downloadTitle.setText("Preparing download");
                downloadInfo.setText("Checking selected release and checksum…");
                downloadProgress.setIndeterminate(true);downloadButton.setVisibility(View.GONE);
            } else if(!queued.isEmpty()) {
                downloadPanel.setVisibility(View.VISIBLE);
                downloadTitle.setText("Download queue");
                downloadInfo.setText(queued.size()+" waiting · Tap Next to continue");
                downloadProgress.setIndeterminate(false);downloadProgress.setProgress(0);
                downloadButton.setVisibility(View.VISIBLE);
                setDownloadButton("Next",this::startNext);
            } else downloadPanel.setVisibility(View.GONE);
            return;
        }
        downloadPanel.setVisibility(View.VISIBLE);
        downloadButton.setVisibility(View.VISIBLE);
        setDownloadButton("Cancel",this::cancelDownload);
        try(Cursor cursor=downloads.query(new DownloadManager.Query().setFilterById(id))) {
            if(cursor==null || !cursor.moveToFirst()) {
                clearPending();updateDownloadProgress();
                notice("Download record expired. Select the app to retry.");
                return;
            }
            int status=cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS));
            long current=cursor.getLong(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR));
            long total=cursor.getLong(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_TOTAL_SIZE_BYTES));
            String name=settings.getString("download_package","ArtCraft").replace("com.artcraft.","");
            if(status==DownloadManager.STATUS_SUCCESSFUL) {
                downloadTitle.setText("Download complete");
                downloadInfo.setText("Verifying downloaded APK…");
                downloadProgress.setIndeterminate(true);
                downloadButton.setVisibility(View.GONE);
                inspectDownload();
                return;
            }
            if(status==DownloadManager.STATUS_FAILED) {
                try {downloads.remove(id);} catch(Exception ignored) {}
                clearPending();downloadPanel.setVisibility(View.GONE);
                notice("Download failed. Please try again.");return;
            }
            downloadTitle.setText((status==DownloadManager.STATUS_PAUSED?"Paused: ":"Downloading ")+name+"…");
            if(total>0) {
                int percent=(int)Math.min(100,100L*current/total);
                downloadProgress.setIndeterminate(false);
                downloadProgress.setProgress(percent);
                downloadInfo.setText(percent+"%  •  "+formatBytes(current)+" / "+formatBytes(total));
            } else {
                downloadProgress.setIndeterminate(true);
                downloadInfo.setText(formatBytes(current)+" received  •  "+(status==DownloadManager.STATUS_PAUSED?"Waiting for network":"Downloading"));
            }
        } catch(Exception e) {
            downloadInfo.setText("Download status temporarily unavailable");
            downloadProgress.setIndeterminate(true);
        }
    }

    private String formatBytes(long size) {
        if(size<1024)return size+" B";
        if(size<1024L*1024)return String.format(Locale.ROOT,"%.1f KB",size/1024.0);
        return String.format(Locale.ROOT,"%.1f MB",size/(1024.0*1024));
    }

    private void cancelDownload() {
        long id=settings.getLong("download_id",-1L);
        if(id<=0)return;
        if(checkingDownload) {notice("Verification is in progress. Cancel after it completes.");return;}
        try { downloads.remove(id); } catch(Exception ignored) {}
        deleteStagedApk();
        readyInstall=null;readyPackage=null;
        clearPending();
        ui.removeCallbacks(progressPoll);
        updateDownloadProgress();
        notice("APK download cancelled. No installed apps were changed.");
    }

    private void clearPending() {
        settings.edit().remove("download_id").remove("download_file").remove("download_sha").remove("install_staged")
            .remove("download_package").remove("download_version").remove("download_size").remove("download_preview").commit();
    }

    private String sha256(File file) throws Exception {
        MessageDigest digest=MessageDigest.getInstance("SHA-256");
        try(FileInputStream stream=new FileInputStream(file)) {
            byte[] bytes=new byte[65536];int n;
            while((n=stream.read(bytes))!=-1)digest.update(bytes,0,n);
        }
        StringBuilder sb=new StringBuilder();
        for(byte b:digest.digest())sb.append(String.format(Locale.ROOT,"%02x",b&0xff));
        return sb.toString();
    }

    private void checkApkIdentity(File file,String expectedPackage,String expectedVersion) throws Exception {
        int flags=Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES;
        PackageInfo apk=getPackageManager().getPackageArchiveInfo(file.getAbsolutePath(),flags);
        if(apk==null || !expectedPackage.equals(apk.packageName))
            throw new IllegalStateException("APK package identity mismatch");
        if(apk.versionName==null || !expectedVersion.equals(apk.versionName))
            throw new IllegalStateException("APK versionName does not match GitHub release tag");
        Set<String> apkCerts=signingDigests(apk);
        if(apkCerts.isEmpty()) throw new IllegalStateException("Cannot verify APK signer");
        String trusted=TrustedSigners.forPackage(this,expectedPackage);
        if(trusted!=null && (apkCerts.size()!=1 || !apkCerts.contains(trusted)))
            throw new IllegalStateException("APK does not match the recorded permanent publisher certificate");
        PackageInfo prior=installed(expectedPackage);
        if(prior==null && trusted==null)
            throw new IllegalStateException("Fresh install blocked: publisher certificate is not yet independently verified");
        if(prior!=null) {
            long oldVersion=Build.VERSION.SDK_INT>=28?prior.getLongVersionCode():prior.versionCode;
            long newVersion=Build.VERSION.SDK_INT>=28?apk.getLongVersionCode():apk.versionCode;
            if(newVersion<=oldVersion)throw new IllegalStateException("APK versionCode must increase");
            if(!apkCerts.equals(signingDigests(prior)))
                throw new IllegalStateException("Signer differs from the installed application; update blocked");
        }
    }

    private Set<String> signingDigests(PackageInfo pkg) throws Exception {
        Signature[] signers;
        if(Build.VERSION.SDK_INT>=28) {
            if(pkg.signingInfo==null)return new HashSet<>();
            signers=pkg.signingInfo.getApkContentsSigners();
        } else signers=pkg.signatures;
        Set<String> values=new HashSet<>();
        if(signers!=null)for(Signature sig:signers) {
            byte[] hashed=MessageDigest.getInstance("SHA-256").digest(sig.toByteArray());
            StringBuilder hex=new StringBuilder();
            for(byte b:hashed)hex.append(String.format(Locale.ROOT,"%02x",b&0xff));
            values.add(hex.toString());
        }
        return values;
    }

    private void offerInstaller(File file,String pkg) {
        if(settings.getBoolean("download_preview",true) && !settings.getBoolean("preview",true)) {
            notice("This verified download is a preview. Enable preview or cancel the download.");return;
        }
        if(Build.VERSION.SDK_INT>=26 && !getPackageManager().canRequestPackageInstalls()) {
            launcherAlert().setTitle("Allow APK installation")
                .setMessage("Android must allow ArtCraft Launcher to request app installations. The system will ask you to confirm the individual APK separately.")
                .setPositiveButton("Open Settings",(d,w)->{
                    Intent i=new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:"+getPackageName()));
                    startActivity(i);
                }).setNegativeButton("Not now",null).show();
        } else {
            launcherAlert().setTitle("APK verified")
                .setMessage("SHA-256, application identity and update compatibility checks passed. Continue to Android's installer?")
.setNegativeButton("Not now",null)
                .setPositiveButton("Continue",(d,w)->{
                    // Rehash immediately before handing the file to Android; a verified file may
                    // have changed while waiting for a user decision.
                    if(checkingDownload)return;
                    checkingDownload=true;updateDownloadProgress();
                    final long expectedId=settings.getLong("download_id",-1L);
                    final String digest=settings.getString("download_sha","");
                    final String version=settings.getString("download_version","");
                    worker.execute(()->{
                        try {
                            // The installer receives a private immutable copy, not external storage.
                            File staged=stageVerifiedApk(file,pkg,version,digest);
                            ui.post(()->{
                                checkingDownload=false;updateDownloadProgress();
                                if(!isDestroyed() && foregroundActive && settings.getLong("download_id",-1L)==expectedId) {
                                    if(settings.edit().putString("install_staged",staged.getName()).commit())
                                        openInstaller(staged,pkg);
                                    else notice("Could not authorize the verified APK URI.");
                                }
                            });
                        } catch(Exception e) {
                            ui.post(()->{
                                checkingDownload=false;
                                if(settings.getLong("download_id",-1L)==expectedId) {
                                    cancelDownload();notice("Install blocked: "+e.getMessage());
                                }
                            });
                        }
                    });
                }).show();
        }
    }

    private File stageVerifiedApk(File source,String pkg,String version,String digest) throws Exception {
        if(!digest.matches("[a-fA-F0-9]{64}") || !source.getName().matches("ArtCraft-[A-Za-z0-9.-]+\\.apk"))
            throw new IllegalStateException("Invalid verification record");
        File folder=new File(getFilesDir(),"verified-apks");
        if(!folder.isDirectory() && !folder.mkdirs())throw new IllegalStateException("Private storage unavailable");
        if(folder.getUsableSpace()<source.length())throw new IllegalStateException("Insufficient storage for verified APK");
        File target=new File(folder,source.getName());
        File temp=File.createTempFile("pending-",".apk",folder);
        try {
            try(FileInputStream in=new FileInputStream(source);
                java.io.FileOutputStream out=new java.io.FileOutputStream(temp)) {
                byte[] buf=new byte[65536];int n;
                while((n=in.read(buf))!=-1)out.write(buf,0,n);
                out.getFD().sync();
            }
            if(!sha256(temp).equalsIgnoreCase(digest))throw new IllegalStateException("APK changed after verification");
            checkApkIdentity(temp,pkg,version);
            if(!temp.renameTo(target))throw new IllegalStateException("Unable to stage verified APK");
            return target;
        } finally {if(temp.exists())temp.delete();}
    }

    private void deleteStagedApk() {
        String name=settings.getString("install_staged","");
        if(name.matches("ArtCraft-[A-Za-z0-9.-]+\\.apk"))
            new File(new File(getFilesDir(),"verified-apks"),name).delete();
    }

    private void openInstaller(File file,String pkg) {
        try {
            Uri uri=new Uri.Builder().scheme("content").authority(getPackageName()+".apks")
                .appendPath(file.getName()).build();
            Intent intent=new Intent(Intent.ACTION_VIEW);
            intent.setDataAndType(uri,"application/vnd.android.package-archive");
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(intent);
        } catch(Exception e) {
            notice("Android installer unavailable: "+e.getMessage());
        }
    }

    private boolean downloadBusy() {
        return preparingDownload || checkingDownload || readyInstall!=null || settings.getLong("download_id",-1L)>0;
    }

    private boolean persistQueue() {
        if(settings.edit().putString("download_queue",DownloadQueue.encode(queued)).commit())return true;
        notice("Unable to save the queue. Retry after storage is available.");
        return false;
    }

    private CatalogClient.App appForKey(String key) {
        for(CatalogClient.App app:CatalogClient.APPS)if(app.key.equals(key) && !app.community)return app;
        return null;
    }

    private void reviewBatch(boolean updates) {
        if(checking || preparingDownload) {notice("Wait for the current release check.");return;}
        if(!catalogLoaded) {refreshCatalog();notice("Check releases first, then open the batch action again.");return;}
        java.util.ArrayList<CatalogClient.App> apps=new java.util.ArrayList<>();
        java.util.ArrayList<CatalogClient.Release> releases=new java.util.ArrayList<>();
        java.util.ArrayList<String> labels=new java.util.ArrayList<>();
        for(CatalogClient.App app:CatalogClient.APPS) {
            if(app.community || queued.stream().anyMatch(e->e.key.equals(app.key))
                    || app.packageName.equals(settings.getString("download_package","")))continue;
            CatalogClient.Release release=available.get(app.key);
            PackageInfo prior=installed(app.packageName);
            if(release==null || (!settings.getBoolean("preview",true) && release.preview))continue;
            if(updates ? prior==null || ReleaseRules.compareVersions(release.version,prior.versionName)<=0
                       : prior!=null || TrustedSigners.forPackage(this,app.packageName)==null)continue;
            apps.add(app);releases.add(release);labels.add(app.name+"  v"+release.version+(release.preview?" · Preview":""));
        }
        if(apps.isEmpty()) {notice("No eligible "+(updates?"updates":"verified fresh installs")+" in the selected channel.");return;}
        boolean[] selected=new boolean[apps.size()];
        java.util.Arrays.fill(selected,true);
        launcherAlert().setTitle(updates?"Update selected apps":"Install selected apps")
            .setMultiChoiceItems(labels.toArray(new String[0]),selected,(dialog,index,checked)->selected[index]=checked)
            .setNegativeButton("Cancel",null)
            .setPositiveButton("Add to queue",(dialog,which)->{
                for(int i=0;i<apps.size();i++)if(selected[i] && queued.size()<DownloadQueue.MAX) {
                    CatalogClient.App app=apps.get(i);
                    CatalogClient.Release release=releases.get(i);
                    if(queued.stream().noneMatch(e->e.key.equals(app.key)))
                        queued.add(new DownloadQueue.Entry(app.key,release.tag,release.preview,release.digest,release.size));
                }
                if(persistQueue()){updateDownloadProgress();if(!downloadBusy())startNext();}
            }).show();
    }

    private void showQueue() {
        java.util.ArrayList<String> names=new java.util.ArrayList<>();
        if(downloadBusy())names.add("Active: "+settings.getString("download_package","Preparing APK"));
        for(DownloadQueue.Entry entry:queued)names.add(entry.key+" · "+entry.tag);
        if(names.isEmpty()) {notice("No active or queued downloads.");return;}
        launcherAlert().setTitle("Download Queue")
            .setMessage(String.join("\n",names))
            .setNegativeButton("Close",null)
            .setNeutralButton("Clear waiting",(d,w)->{queued.clear();persistQueue();updateDownloadProgress();})
            .setPositiveButton(downloadBusy()?"Cancel active":"Start next",(d,w)->{
                if(downloadBusy())cancelDownload();else startNext();
            }).show();
    }

    private void startNext() {
        if(downloadBusy() || queued.isEmpty())return;
        DownloadQueue.Entry entry=queued.get(0);
        CatalogClient.App app=appForKey(entry.key);
        if(app==null || (!settings.getBoolean("preview",true) && entry.preview)) {
            queued.remove(0);persistQueue();updateDownloadProgress();
            notice("Queued release is no longer eligible in this channel.");return;
        }
        preparingDownload=true;
        notice("Revalidating queued "+app.name+" release…");
        worker.execute(()->{
            try {
                CatalogClient.Release release=CatalogClient.fetchExact(app,entry.tag,entry.preview);
                if(!entry.digest.equals(release.digest) || entry.size!=release.size || entry.preview!=release.preview)
                    throw new IllegalStateException("Selected release asset changed; remove and review again");
                String digest=CatalogClient.expectedSha256(release);
                ui.post(()->{
                    preparingDownload=false;
                    if(isDestroyed() || !foregroundActive || queued.isEmpty() || !queued.get(0).equals(entry))return;
                    if(!settings.getBoolean("preview",true) && release.preview) {notice("Preview channel is disabled.");return;}
                    PackageInfo prior=installed(app.packageName);
                    if(prior!=null && ReleaseRules.compareVersions(release.version,prior.versionName)<=0) {
                        queued.remove(0);persistQueue();updateDownloadProgress();notice("Already installed or newer; select Next.");return;
                    }
                    enqueue(app,release,digest);
                });
            } catch(Exception e) {
                ui.post(()->{preparingDownload=false;updateDownloadProgress();notice("Queue paused: "+e.getMessage()+". Tap Next to retry or clear waiting.");});
            }
        });
    }

    private void reconcileInstalledDownload() {
        if(settings.getLong("download_id",-1L)<=0)return;
        String pkg=settings.getString("download_package","");
        String version=settings.getString("download_version","");
        PackageInfo current=installed(pkg);
        if(current!=null && version.equals(current.versionName) && !settings.getString("install_staged","").isEmpty()) {
            long id=settings.getLong("download_id",-1L);
            try { downloads.remove(id); } catch(Exception ignored) {}
            deleteStagedApk();
            readyInstall=null;readyPackage=null;
            clearPending();updateDownloadProgress();updateCards();
            notice("Installation detected. Select Next to continue the queue.");
        }
    }

    private String appearance() {
        return GlassMenuSurface.normalize(settings.getString("menu_glass_mode","standard"));
    }

    private void styleWindow(Window window) {
        String mode=appearance();
        if(window!=null && !"standard".equals(mode))
            new GlassMenuSurface(this,mode,dark).attach(window.getDecorView(),window);
    }

    private AlertDialog.Builder launcherAlert() {
        if("standard".equals(appearance())) return new AlertDialog.Builder(this);
        int theme=dark?android.R.style.Theme_Material_Dialog_Alert:
                android.R.style.Theme_Material_Light_Dialog_Alert;
        return new AlertDialog.Builder(this,theme) {
            @Override public AlertDialog show() {
                AlertDialog dialog=create();
                dialog.show();
                styleWindow(dialog.getWindow());
                return dialog;
            }
        };
    }

    private void notice(String message) {
        if(banner!=null)banner.setText(message);
    }
}
