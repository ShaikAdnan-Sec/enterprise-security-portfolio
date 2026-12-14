package com.orvessa.cardswitch;

final class StandIn {
    private StandIn() {
    }

    static boolean approves(long limitSen, long amountSen) {
        return limitSen == 0 || amountSen <= limitSen;
    }
}
