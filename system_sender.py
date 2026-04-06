import meshtastic
import meshtastic.serial_interface
import psutil
import time
import sys
import signal

INTERVAL = 60 # seconds between reports

interface = None


def cleanup(sig, frame):
    print("\nStopping...")
    if interface:
        interface.close()
    sys.exit(0)


signal.signal(signal.SIGINT, cleanup)
signal.signal(signal.SIGTERM, cleanup)


def get_cpu_message():
    lines = ["[CPU]"]
    core_usage = psutil.cpu_percent(interval=0.5, percpu=True)
    cores = " ".join(f"C{i}:{u:.0f}%" for i, u in enumerate(core_usage))
    lines.append(cores)
    lines.append(f"Tot:{psutil.cpu_percent()}%")

    temps = psutil.sensors_temperatures()
    if temps:
        for name, entries in temps.items():
            for entry in entries[:3]:
                label = entry.label or name
                lines.append(f"{label}:{entry.current:.0f}C")

    boot = psutil.boot_time()
    uptime_s = int(time.time() - boot)
    h, r = divmod(uptime_s, 3600)
    m, _ = divmod(r, 60)
    lines.append(f"Up:{h}h{m}m")

    return " | ".join(lines)


def get_ram_processes_message():
    lines = ["[RAM]"]
    mem = psutil.virtual_memory()
    used = mem.used / (1024 ** 3)
    total = mem.total / (1024 ** 3)
    lines.append(f"{used:.1f}/{total:.1f}GB({mem.percent}%)")

    swap = psutil.swap_memory()
    if swap.total > 0:
        lines.append(f"Sw:{swap.used / (1024**3):.1f}/{swap.total / (1024**3):.1f}GB")

    lines.append("[TOP5]")
    procs = []
    for p in psutil.process_iter(["name", "memory_percent"]):
        try:
            info = p.info
            if info["memory_percent"] and info["memory_percent"] > 0.1:
                procs.append(info)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    procs.sort(key=lambda x: x["memory_percent"], reverse=True)
    for p in procs[:5]:
        name = p["name"][:10]
        lines.append(f"{name}:{p['memory_percent']:.1f}%")

    return " | ".join(lines)


def get_network_message():
    lines = ["[NET]"]

    net1 = psutil.net_io_counters()
    time.sleep(0.5)
    net2 = psutil.net_io_counters()

    rx_rate = (net2.bytes_recv - net1.bytes_recv) / 512
    tx_rate = (net2.bytes_sent - net1.bytes_sent) / 512
    lines.append(f"RX:{rx_rate:.1f}KB/s TX:{tx_rate:.1f}KB/s")

    rx_total = net2.bytes_recv / (1024 ** 2)
    tx_total = net2.bytes_sent / (1024 ** 2)
    lines.append(f"TotRX:{rx_total:.0f}MB TX:{tx_total:.0f}MB")

    addrs = psutil.net_if_addrs()
    stats = psutil.net_if_stats()
    for iface, addr_list in addrs.items():
        if iface == "lo":
            continue
        if iface in stats and stats[iface].isup:
            for addr in addr_list:
                if addr.family.name == "AF_INET":
                    lines.append(f"{iface}:{addr.address}")
                    break

    disk = psutil.disk_usage("/")
    lines.append(f"Disk:{disk.used / (1024**3):.0f}/{disk.total / (1024**3):.0f}GB({disk.percent}%)")

    return " | ".join(lines)


def truncate(msg, max_len=228):
    """Truncate to fit meshtastic text payload"""
    if len(msg.encode("utf-8")) <= max_len:
        return msg
    return msg.encode("utf-8")[:max_len].decode("utf-8", errors="ignore")


def send_report(interface, report_num):
    messages = [
        ("CPU", get_cpu_message),
        ("RAM", get_ram_processes_message),
        ("NET", get_network_message),
    ]

    for name, msg_func in messages:
        msg = truncate(msg_func())
        print(f"  [{name}] {msg}")
        interface.sendText(msg)
        time.sleep(2)


def main():
    global interface

    print("Connecting to meshtastic device...")
    interface = meshtastic.serial_interface.SerialInterface()
    time.sleep(2)

    my_node = interface.myInfo.my_node_num
    print(f"Connected! Node: {my_node}")
    print(f"Sending system reports every {INTERVAL}s")
    print("Press Ctrl+C to stop.\n")

    report_num = 0
    while True:
        report_num += 1
        ts = time.strftime("%H:%M:%S")
        print(f"--- Report #{report_num} @ {ts} ---")
        try:
            send_report(interface, report_num)
        except Exception as e:
            print(f"  Error: {e}")
        print()
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
