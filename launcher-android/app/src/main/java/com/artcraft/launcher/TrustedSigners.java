package com.artcraft.launcher;

/** Public certificate SHA-256 pins from the owner repository's suite release gate registry. */
final class TrustedSigners {
    private TrustedSigners() {}
    private static volatile java.util.Properties audited;
    static String forPackage(android.content.Context context,String packageName) {
        String pin=forPackage(packageName);
        if(pin!=null)return pin;
        java.util.Properties props=audited;
        if(props==null) {
            synchronized(TrustedSigners.class) {
                props=audited;
                if(props==null) {
                    props=new java.util.Properties();
                    try(java.io.InputStream input=context.getAssets().open("verified-signers.properties")) {
                        props.load(input);
                    } catch(java.io.IOException ignored) {}
                    audited=props;
                }
            }
        }
        String candidate=props.getProperty(packageName);
        return candidate!=null && candidate.matches("[a-f0-9]{64}")?candidate:null;
    }
    static String forPackage(String packageName) {
        switch(packageName) {
            case "com.artcraft.photocraft": return "edda8ab30390e383e10450193b8ae5864312a6ff80e9d6c7f3437816524e6936";
            case "com.artcraft.vectorcraft": return "7fc384231187a50f7ac3d6fe45e1f0c5b728e195ef24e783b087dce0d3af93f5";
            case "com.artcraft.designcraft": return "c45236b436cbfbfbeade716b11cb24a50a795a6af3f147132ce6f19753fea394";
            case "com.artcraft.lightcraft": return "b2c894be26afd541ed9915aa3861b82b040f938dfcd84d853feaed8ce29bf2f4";
            default: return null;
        }
    }
}
