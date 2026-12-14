package com.orvessa.cardswitch;

import java.io.Serializable;

record Terminal(String terminalId, String merchantId, String merchantName, String mcc, String city,
                String tpk, String tak) implements Serializable {
}
