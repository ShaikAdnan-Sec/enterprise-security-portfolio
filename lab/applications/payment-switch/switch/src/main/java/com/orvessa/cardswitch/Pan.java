package com.orvessa.cardswitch;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.security.GeneralSecurityException;
import java.util.HexFormat;

final class Pan {
    private Pan() {
    }

    static String first6(String pan) {
        return pan == null || pan.length() < 13 ? null : pan.substring(0, 6);
    }

    static String last4(String pan) {
        return pan == null || pan.length() < 13 ? null : pan.substring(pan.length() - 4);
    }

    static String account(String pan) {
        return pan.substring(pan.length() - 13, pan.length() - 1);
    }

    static String token(byte[] key, String pan) {
        if (pan == null) {
            return null;
        }
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(key, "HmacSHA256"));
            return HexFormat.of().formatHex(mac.doFinal(pan.getBytes(java.nio.charset.StandardCharsets.US_ASCII)));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }
}
