# Forward Windows localhost port 8092 to the spare Docker publish port 28092.
# Used only when Docker Desktop accepts the browser connection on 8092 and
# then sends no HTTP response. ASCII-only for Windows PowerShell 5.1.
# Docker Desktop can keep 8092 busy for a few seconds after the publish
# container releases it, so the listener retries the bind and writes a log.
param(
  [int]$ListenPort = 8092,
  [int]$TargetPort = 28092
)

$ErrorActionPreference = 'Stop'
$logPath = Join-Path $env:TEMP 'vks-port-forward.log'
$readyPath = Join-Path $env:TEMP 'vks-port-forward.ready'
if (Test-Path -LiteralPath $readyPath) {
  Remove-Item -LiteralPath $readyPath -Force -ErrorAction SilentlyContinue
}

function Write-ForwardLog([string]$Message) {
  $line = ('{0} {1}' -f (Get-Date -Format 'HH:mm:ss'), $Message)
  Add-Content -LiteralPath $logPath -Value $line -Encoding ASCII
}

Write-ForwardLog ("starting listen={0} target={1}" -f $ListenPort, $TargetPort)

Add-Type -TypeDefinition @"
using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Threading;

public static class VksPortForward {
  public static string LogPath;
  public static string ReadyPath;

  public static void Run(int listenPort, int targetPort) {
    TcpListener ipv4 = BindWithRetry(listenPort);
    ThreadPool.QueueUserWorkItem(_ => AcceptLoop(ipv4, targetPort));
    try {
      var ipv6 = new TcpListener(IPAddress.IPv6Loopback, listenPort);
      ipv6.Server.DualMode = false;
      ipv6.Start();
      ThreadPool.QueueUserWorkItem(_ => AcceptLoop(ipv6, targetPort));
    } catch (Exception ex) {
      Log("ipv6 listen skipped: " + ex.Message);
    }
    try {
      File.WriteAllText(ReadyPath, "ready");
    } catch (Exception ex) {
      Log("ready file failed: " + ex.Message);
    }
    Log("listening on " + listenPort);
    Thread.Sleep(Timeout.Infinite);
  }

  static TcpListener BindWithRetry(int listenPort) {
    Exception last = null;
    for (int attempt = 1; attempt <= 90; attempt++) {
      TcpListener listener = null;
      try {
        listener = new TcpListener(IPAddress.Loopback, listenPort);
        listener.Start();
        if (attempt > 1) Log("bound " + listenPort + " on attempt " + attempt);
        return listener;
      } catch (Exception ex) {
        last = ex;
        try { if (listener != null) listener.Stop(); } catch {}
        Log("bind " + listenPort + " failed (" + attempt + "): " + ex.Message);
        Thread.Sleep(500);
      }
    }
    throw last;
  }

  static void AcceptLoop(TcpListener listener, int targetPort) {
    while (true) {
      try {
        var client = listener.AcceptTcpClient();
        ThreadPool.QueueUserWorkItem(_ => Handle(client, targetPort));
      } catch (Exception ex) {
        Log("accept failed: " + ex.Message);
        Thread.Sleep(200);
      }
    }
  }

  static void Handle(TcpClient client, int targetPort) {
    TcpClient remote = null;
    try {
      client.NoDelay = true;
      remote = new TcpClient();
      remote.NoDelay = true;
      Connect(remote, targetPort);
      var clientStream = client.GetStream();
      var remoteStream = remote.GetStream();
      var upstream = new Thread(() => Pump(clientStream, remoteStream));
      upstream.IsBackground = true;
      upstream.Start();
      Pump(remoteStream, clientStream);
      upstream.Join(2000);
    } catch (Exception ex) {
      Log("forward failed: " + ex.Message);
    } finally {
      try { client.Close(); } catch {}
      try { if (remote != null) remote.Close(); } catch {}
    }
  }

  static void Connect(TcpClient remote, int targetPort) {
    var result = remote.BeginConnect(IPAddress.Loopback, targetPort, null, null);
    if (!result.AsyncWaitHandle.WaitOne(3000)) {
      remote.Close();
      throw new TimeoutException("connect to " + targetPort + " timed out");
    }
    remote.EndConnect(result);
  }

  static void Pump(NetworkStream from, NetworkStream to) {
    var buffer = new byte[8192];
    try {
      int read;
      while ((read = from.Read(buffer, 0, buffer.Length)) > 0) {
        to.Write(buffer, 0, read);
        to.Flush();
      }
      try { to.Socket.Shutdown(SocketShutdown.Send); } catch {}
    } catch {
    }
  }

  static void Log(string message) {
    try {
      if (string.IsNullOrEmpty(LogPath)) return;
      File.AppendAllText(LogPath, DateTime.Now.ToString("HH:mm:ss") + " " + message + "\r\n");
    } catch {
    }
  }
}
"@

[VksPortForward]::LogPath = $logPath
[VksPortForward]::ReadyPath = $readyPath
try {
  [VksPortForward]::Run($ListenPort, $TargetPort)
} catch {
  Write-ForwardLog ("stopped: " + $_.Exception.Message)
  exit 1
}
