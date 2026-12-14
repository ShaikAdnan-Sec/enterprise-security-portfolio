package com.orvessa.cardswitch;

import org.jpos.transaction.ContextConstants;

final class Keys {
    static final String REQUEST = ContextConstants.REQUEST.toString();
    static final String RESPONSE = ContextConstants.RESPONSE.toString();
    static final String TXNNAME = ContextConstants.TXNNAME.toString();
    static final String DESTINATION = ContextConstants.DESTINATION.toString();
    static final String STARTED = "STARTED";
    static final String TERMINAL = "TERMINAL";
    static final String MAC_VERIFIED = "MAC_VERIFIED";
    static final String NETWORK_PIN_BLOCK = "NETWORK_PIN_BLOCK";
    static final String NETWORK_REQUEST = "NETWORK_REQUEST";
    static final String NETWORK_RESPONSE = "NETWORK_RESPONSE";
    static final String STAND_IN = "STAND_IN";
    static final String ORIGINAL = "ORIGINAL";
    static final String SKIP_NETWORK = "SKIP_NETWORK";

    private Keys() {
    }
}
