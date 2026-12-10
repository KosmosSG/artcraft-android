final class NavigationPolicyTest {
    static void check(boolean condition, String name) {
        if (!condition) throw new AssertionError(name);
    }
    public static void main(String[] args) {
        ArtCraftNavigationPolicy policy = new ArtCraftNavigationPolicy();
        check(!policy.consumeEdgeCommit(), "unconfirmed commit");
        for (String edge : new String[]{"left", "right"}) {
            policy.onEdgeStarted(true);
            check(policy.consumeEdgeCommit(), edge + " without progress");
            check(!policy.consumeEdgeCommit(), edge + " duplicate commit");
            policy.onEdgeStarted(true);
            policy.onEdgeCancelled();
            check(!policy.consumeEdgeCommit(), edge + " cancelled");
        }
        policy.onEdgeStarted(true);
        policy.onEdgeStarted(false);
        check(!policy.consumeEdgeCommit(), "unsupported edge clears confirmation");
        check(policy.allowLegacyBack(0), "initial legacy back");
        policy.notePhysicalBack(true, 1000);
        check(!policy.allowLegacyBack(1000), "physical key");
        check(!policy.allowLegacyBack(1600), "guard boundary");
        check(policy.allowLegacyBack(1601), "legacy back after guard");
        policy.notePhysicalBack(false, 1700);
        check(policy.allowLegacyBack(1700), "unrelated key");
        policy.notePhysicalBack(true, 1800);
        check(!policy.allowLegacyBack(2000), "new physical key");
        check(new ArtCraftNavigationPolicy().allowLegacyBack(2000), "instance isolation");
        System.out.println("NavigationPolicyTest passed");
    }
}
