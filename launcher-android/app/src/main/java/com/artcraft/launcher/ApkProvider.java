package com.artcraft.launcher;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import java.io.File;
import java.io.FileNotFoundException;

/** Read-only content URI grant for a verified, app-owned downloaded APK. */
public final class ApkProvider extends ContentProvider {
    // Per-variant authority: works for both official and side-by-side TEST APKs.
    @Override public boolean onCreate() { return true; }
    @Override public String getType(Uri uri) { return "application/vnd.android.package-archive"; }
    @Override public ParcelFileDescriptor openFile(Uri uri,String mode) throws FileNotFoundException {
        if(!"r".equals(mode) || !"content".equals(uri.getScheme()) || uri.getPathSegments().size()!=1 ||
            !getContext().getPackageName().concat(".apks").equals(uri.getAuthority()))
            throw new FileNotFoundException("Read-only APK URI");
        String name=uri.getLastPathSegment();
        if(name==null || !name.matches("ArtCraft-[A-Za-z0-9.-]+\\.apk"))
            throw new FileNotFoundException("Invalid APK filename");
        String authorized=getContext().getSharedPreferences("launcher",android.content.Context.MODE_PRIVATE)
            .getString("install_staged","");
        if(!name.equals(authorized))throw new FileNotFoundException("APK URI is not authorized");
        File folder=new File(getContext().getFilesDir(),"verified-apks");
        File apk=new File(folder,name);
        try {
            if(!apk.getCanonicalFile().getParentFile().equals(folder.getCanonicalFile()))
                throw new FileNotFoundException("Invalid APK path");
        } catch(java.io.IOException e) { throw new FileNotFoundException(e.getMessage()); }
        return ParcelFileDescriptor.open(apk,ParcelFileDescriptor.MODE_READ_ONLY);
    }
    @Override public Cursor query(Uri uri,String[] projection,String selection,String[] selectionArgs,String sortOrder) { return null; }
    @Override public Uri insert(Uri uri,ContentValues values) { throw new UnsupportedOperationException(); }
    @Override public int delete(Uri uri,String selection,String[] selectionArgs) { throw new UnsupportedOperationException(); }
    @Override public int update(Uri uri,ContentValues values,String selection,String[] selectionArgs) { throw new UnsupportedOperationException(); }
}
