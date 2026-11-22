"""Run the unchanged sealed origin with a Windows graceful-break handler."""
import signal
import origin

def stop(signum,frame):
    raise KeyboardInterrupt

if __name__=='__main__':
    for name in ('SIGINT','SIGBREAK','SIGTERM'):
        if hasattr(signal,name):signal.signal(getattr(signal,name),stop)
    origin.main()
