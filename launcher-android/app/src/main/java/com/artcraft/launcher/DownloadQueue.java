package com.artcraft.launcher;

import org.json.JSONArray;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Objects;

/** Small private persisted queue: no executable URLs or unchecked filesystem paths. */
final class DownloadQueue {
    static final int MAX=13;
    static final class Entry {
        final String key,tag;
        final boolean preview;
        Entry(String key,String tag,boolean preview) {this.key=key;this.tag=tag;this.preview=preview;}
        @Override public boolean equals(Object other) {
            if(!(other instanceof Entry))return false;
            Entry e=(Entry)other;
            return key.equals(e.key)&&tag.equals(e.tag)&&preview==e.preview;
        }
        @Override public int hashCode(){return Objects.hash(key,tag,preview);}
    }
    static String encode(List<Entry> entries) {
        JSONArray array=new JSONArray();
        try {
            for(Entry e:entries) {
                if(array.length()>=MAX)break;
                array.put(new JSONObject().put("key",e.key).put("tag",e.tag).put("preview",e.preview));
            }
            return array.toString();
        }catch(Exception e){throw new IllegalStateException("Invalid queue record",e);}
    }
    static ArrayList<Entry> decode(String raw) {
        ArrayList<Entry> result=new ArrayList<>();
        if(raw==null||raw.length()>16384)return result;
        HashSet<String> seen=new HashSet<>();
        try {
            JSONArray entries=new JSONArray(raw);
            for(int i=0;i<entries.length()&&result.size()<MAX;i++) {
                JSONObject e=entries.getJSONObject(i);
                String key=e.getString("key"),tag=e.getString("tag");
                if(!key.matches("[a-z]{1,24}") || ReleaseRules.versionForTag(key,tag)==null || !seen.add(key))continue;
                result.add(new Entry(key,tag,e.optBoolean("preview",true)));
            }
        }catch(Exception invalid){result.clear();}
        return result;
    }
}
