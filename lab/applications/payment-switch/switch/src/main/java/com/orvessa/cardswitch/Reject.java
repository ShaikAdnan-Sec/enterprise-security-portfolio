package com.orvessa.cardswitch;

import org.jpos.transaction.Context;
import org.jpos.transaction.TransactionParticipant;

import java.io.Serializable;

public class Reject implements TransactionParticipant {
    @Override
    public int prepare(long id, Serializable context) {
        Context ctx = (Context) context;
        return Responses.decline(ctx, "12", "unsupported message type " + ctx.getString(Keys.TXNNAME));
    }
}
