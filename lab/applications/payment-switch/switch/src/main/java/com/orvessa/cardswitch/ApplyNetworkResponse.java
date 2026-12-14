package com.orvessa.cardswitch;

import org.jpos.core.Configurable;
import org.jpos.core.Configuration;
import org.jpos.iso.ISOMsg;
import org.jpos.transaction.Context;
import org.jpos.transaction.TransactionParticipant;

import java.io.Serializable;
import java.security.SecureRandom;

public class ApplyNetworkResponse implements TransactionParticipant, Configurable {
    private static final SecureRandom RANDOM = new SecureRandom();
    private long standInLimit;

    @Override
    public void setConfiguration(Configuration cfg) {
        standInLimit = cfg.getLong("stand-in-limit", 0L);
    }

    @Override
    public int prepare(long id, Serializable context) {
        Context ctx = (Context) context;
        ISOMsg req = ctx.get(Keys.REQUEST);
        ISOMsg resp = ctx.get(Keys.RESPONSE);
        ISOMsg network = ctx.get(Keys.NETWORK_RESPONSE);
        if (network != null) {
            resp.set(39, network.getString(39));
            if (network.hasField(38)) {
                resp.set(38, network.getString(38));
            }
            return PREPARED | NO_JOIN | READONLY;
        }
        long amount = Long.parseLong(req.getString(4));
        if (StandIn.approves(standInLimit, amount)) {
            resp.set(39, "00");
            resp.set(38, String.format("S%05d", RANDOM.nextInt(100000)));
            ctx.put(Keys.STAND_IN, true);
            ctx.log("stand-in approval for " + amount + " sen; limit " + standInLimit);
        } else {
            resp.set(39, "91");
        }
        return PREPARED | NO_JOIN | READONLY;
    }
}
