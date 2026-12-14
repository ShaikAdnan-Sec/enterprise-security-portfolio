package com.orvessa.cardswitch;

import org.jpos.iso.ISOMsg;
import org.jpos.transaction.Context;
import org.jpos.transaction.TransactionConstants;

final class Responses {
    private Responses() {
    }

    static int decline(Context ctx, String code, String reason) {
        ISOMsg resp = ctx.get(Keys.RESPONSE);
        if (resp != null) {
            resp.set(39, code);
            resp.unset(38);
        }
        ctx.log("declined " + code + ": " + reason);
        return TransactionConstants.ABORTED | TransactionConstants.NO_JOIN;
    }
}
