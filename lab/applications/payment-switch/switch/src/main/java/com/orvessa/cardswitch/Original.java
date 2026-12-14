package com.orvessa.cardswitch;

import java.io.Serializable;

record Original(long id, String stan, String transmitted, String rrn, long amountSen, String responseCode,
                boolean standIn, boolean reversed) implements Serializable {
}
