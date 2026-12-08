package com.artcraft.launcher;

/** Public certificate SHA-256 pins from the owner repository's suite release gate registry. */
final class TrustedSigners {
    private TrustedSigners() {}
    static String forPackage(String packageName) {
        switch(packageName) {
            case "com.artcraft.photocraft": return "45933a886c258e5be9f98ba68dc37e5ee2dd543a6efde008e407879bc9dc59ef";
            case "com.artcraft.vectorcraft": return "7fc384231187a50f7ac3d6fe45e1f0c5b728e195ef24e783b087dce0d3af93f5";
            case "com.artcraft.designcraft": return "c45236b436cbfbfbeade716b11cb24a50a795a6af3f147132ce6f19753fea394";
            case "com.artcraft.lightcraft": return "b2c894be26afd541ed9915aa3861b82b040f938dfcd84d853feaed8ce29bf2f4";
            default: return null;
        }
    }
}
