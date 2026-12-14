package com.orvessa.cardswitch;

import org.jpos.iso.ISOMsg;
import org.jpos.transaction.Context;
import org.jpos.transaction.TransactionParticipant;

import java.io.Serializable;

public class Echo implements TransactionParticipant {
    @Override
    public int prepare(long id, Serializable context) {
        Context ctx = (Context) context;
        ISOMsg resp = ctx.get(Keys.RESPONSE);
        resp.set(39, "00");
        return PREPARED | NO_JOIN | READONLY;
    }
}
