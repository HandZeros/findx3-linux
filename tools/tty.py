#!/usr/bin/env python3
"""极简交互式 TCP/telnet 客户端（Windows 上没有 telnet 客户端时用来连手机 initramfs 的 telnetd）。

用法： python tools/tty.py 172.16.42.1 23
退出： Ctrl-]   （telnet 惯例）
依赖： 纯 stdlib（Windows 下用 msvcrt 原始按键，Linux/mac 用 tty raw）。
"""
import os
import socket
import sys
import threading

IAC, DONT, DO, WONT, WILL, SB, SE = 255, 254, 253, 252, 251, 250, 240


def strip_telnet(sock, data, out):
    """把服务端数据里的 telnet 协商剥掉；对 DO/WILL 一律回 WONT/DONT（不回显、不做选项）。"""
    i = 0
    n = len(data)
    while i < n:
        b = data[i]
        if b != IAC:
            out.append(b)
            i += 1
            continue
        if i + 1 >= n:
            break
        cmd = data[i + 1]
        if cmd == IAC:
            out.append(IAC)
            i += 2
        elif cmd in (DO, DONT, WILL, WONT):
            if i + 2 >= n:
                break
            opt = data[i + 2]
            if cmd == DO:
                sock.sendall(bytes([IAC, WONT, opt]))
            elif cmd == WILL:
                sock.sendall(bytes([IAC, DONT, opt]))
            i += 3
        elif cmd == SB:
            j = data.find(bytes([IAC, SE]), i + 2)
            i = (j + 2) if j >= 0 else n
        else:
            i += 2
    return bytes(out)


def main():
    host = sys.argv[1] if len(sys.argv) > 1 else "172.16.42.1"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 23
    s = socket.create_connection((host, port), timeout=10)
    s.settimeout(0.2)
    print("[tty] connected %s:%d  (Ctrl-] 退出)" % (host, port), flush=True)

    stop = threading.Event()

    def reader():
        while not stop.is_set():
            try:
                data = s.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if not data:
                break
            buf = strip_telnet(s, data, [])
            if buf:
                sys.stdout.buffer.write(buf)
                sys.stdout.buffer.flush()
        stop.set()

    threading.Thread(target=reader, daemon=True).start()

    if os.name == "nt":
        import msvcrt

        while not stop.is_set():
            if not msvcrt.kbhit():
                stop.wait(0.02)
                continue
            ch = msvcrt.getwch()
            if ch == "\x1d":  # Ctrl-]
                break
            if ch in ("\x00", "\xe0"):
                msvcrt.getwch()
                continue
            if ch == "\r":
                s.sendall(b"\r\n")
            elif ch == "\x08":
                s.sendall(b"\x08")
            elif ch == "\x03":
                s.sendall(b"\x03")
            else:
                s.sendall(ch.encode("utf-8", "replace"))
    else:
        import select
        import tty

        fd = sys.stdin.fileno()
        old = tty.tcgetattr(fd) if hasattr(tty, "tcgetattr") else None
        try:
            import termios

            old = termios.tcgetattr(fd)
            tty.setraw(fd)
            while not stop.is_set():
                r, _, _ = select.select([sys.stdin], [], [], 0.1)
                if not r:
                    continue
                ch = os.read(fd, 1)
                if ch == b"\x1d":
                    break
                s.sendall(ch)
        finally:
            if old is not None and hasattr(tty, "tcsetattr"):
                import termios

                termios.tcsetattr(fd, termios.TCSADRAIN, old)

    stop.set()
    try:
        s.close()
    except OSError:
        pass


if __name__ == "__main__":
    main()
