# Forward Windows localhost port 8092 to the spare Docker publish port 28092.
# Used only when Docker Desktop accepts the browser connection on 8092 and
# then sends no HTTP response. ASCII-only for Windows PowerShell 5.1.
param(
  [int]$ListenPort = 8092,
  [int]$TargetPort = 28092
)

$ErrorActionPreference = 'Stop'

Add-Type -TypeDefinition @"
using System;
using System.Net;
using System.Net.Sockets;
using System.Threading;

public static class VksPortForward {
  public static void Run(int listenPort, int targetPort) {
    var ipv4 = new TcpListener(IPAddress.Loopback, listenPort);
    ipv4.Start();
    ThreadPool.QueueUserWorkItem(_ => AcceptLoop(ipv4, targetPort));
    try {
      var ipv6 = new TcpListener(IPAddress.IPv6Loopback, listenPort);
      ipv6.Server.DualMode = false;
      ipv6.Start();
      ThreadPool.QueueUserWorkItem(_ => AcceptLoop(ipv6, targetPort));
    } catch (SocketException) {
    }
    Thread.Sleep(Timeout.Infinite);
  }

  static void AcceptLoop(TcpListener listener, int targetPort) {
    while (true) {
      var client = listener.AcceptTcpClient();
      ThreadPool.QueueUserWorkItem(_ => Handle(client, targetPort));
    }
  }

  static void Handle(TcpClient client, int targetPort) {
    TcpClient remote = null;
    try {
      client.NoDelay = true;
      remote = new TcpClient();
      remote.NoDelay = true;
      remote.Connect(IPAddress.Loopback, targetPort);
      var clientStream = client.GetStream();
      var remoteStream = remote.GetStream();
      var upstream = new Thread(() => Pump(clientStream, remoteStream));
      upstream.IsBackground = true;
      upstream.Start();
      Pump(remoteStream, clientStream);
      upstream.Join(2000);
    } catch {
    } finally {
      try { client.Close(); } catch {}
      try { if (remote != null) remote.Close(); } catch {}
    }
  }

  static void Pump(NetworkStream from, NetworkStream to) {
    var buffer = new byte[8192];
    try {
      int read;
      while ((read = from.Read(buffer, 0, buffer.Length)) > 0) {
        to.Write(buffer, 0, read);
        to.Flush();
      }
    } catch {
    }
  }
}
"@

[VksPortForward]::Run($ListenPort, $TargetPort)
