package com.orvessa.cardswitch;

import org.jpos.q2.QBeanSupport;
import org.jpos.util.NameRegistrar;

import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.EOFException;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;

public class HsmClient extends QBeanSupport {
    private static final String NAME = "hsm";
    private String host;
    private int port;
    private int timeout;
    private Socket socket;
    private DataInputStream in;
    private DataOutputStream out;
    private int counter;

    @Override
    protected void startService() {
        host = cfg.get("host", "hsm");
        port = cfg.getInt("port", 1500);
        timeout = cfg.getInt("timeout", 5000);
        NameRegistrar.register(NAME, this);
    }

    @Override
    protected void stopService() {
        NameRegistrar.unregister(NAME);
        disconnect();
    }

    public synchronized String command(String command) throws IOException {
        for (int attempt = 1; ; attempt++) {
            try {
                if (socket == null) {
                    socket = new Socket();
                    socket.connect(new InetSocketAddress(host, port), timeout);
                    socket.setSoTimeout(timeout);
                    socket.setTcpNoDelay(true);
                    in = new DataInputStream(socket.getInputStream());
                    out = new DataOutputStream(socket.getOutputStream());
                }
                counter = (counter + 1) % 10000;
                byte[] payload = (String.format("%04d", counter) + command).getBytes(StandardCharsets.US_ASCII);
                byte[] frame = new byte[payload.length + 2];
                frame[0] = (byte) (payload.length >> 8);
                frame[1] = (byte) payload.length;
                System.arraycopy(payload, 0, frame, 2, payload.length);
                out.write(frame);
                out.flush();
                int length = in.readUnsignedShort();
                byte[] reply = in.readNBytes(length);
                if (reply.length < length) {
                    throw new EOFException("HSM closed the connection");
                }
                return new String(reply, StandardCharsets.US_ASCII).substring(4);
            } catch (IOException e) {
                disconnect();
                if (attempt >= 2) {
                    throw e;
                }
            }
        }
    }

    private void disconnect() {
        try {
            if (socket != null) {
                socket.close();
            }
        } catch (IOException ignored) {
        }
        socket = null;
    }

    static HsmClient get() {
        HsmClient hsm = NameRegistrar.getIfExists(NAME);
        if (hsm == null) {
            throw new IllegalStateException("HSM client not started");
        }
        return hsm;
    }
}
