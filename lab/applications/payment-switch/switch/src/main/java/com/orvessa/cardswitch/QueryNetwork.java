package com.orvessa.cardswitch;

import org.jpos.core.Configurable;
import org.jpos.core.Configuration;
import org.jpos.iso.ISOException;
import org.jpos.iso.ISOMsg;
import org.jpos.iso.MUX;
import org.jpos.transaction.Context;
import org.jpos.transaction.TransactionParticipant;
import org.jpos.util.NameRegistrar;

import java.io.Serializable;

public class QueryNetwork implements TransactionParticipant, Configurable {
    private long timeout;

    @Override
    public void setConfiguration(Configuration cfg) {
        timeout = cfg.getLong("timeout", 8000L);
    }

    @Override
    public int prepare(long id, Serializable context) {
        Context ctx = (Context) context;
        ISOMsg request = ctx.get(Keys.NETWORK_REQUEST);
        if (request == null) {
            return PREPARED | NO_JOIN | READONLY;
        }
        String destination = ctx.getString(Keys.DESTINATION, "network");
        MUX mux = NameRegistrar.getIfExists("mux." + destination);
        if (mux == null || !mux.isConnected()) {
            ctx.log("destination " + destination + " is not connected");
            return PREPARED | NO_JOIN | READONLY;
        }
        try {
            ISOMsg response = mux.request(request, timeout);
            if (response != null) {
                ctx.put(Keys.NETWORK_RESPONSE, response);
            } else {
                ctx.log("destination " + destination + " did not respond within " + timeout + " ms");
            }
        } catch (ISOException e) {
            ctx.log(e);
        }
        return PREPARED | NO_JOIN | READONLY;
    }
}
