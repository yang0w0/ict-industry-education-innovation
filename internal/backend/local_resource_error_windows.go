package backend

import "syscall"

// Go's symbolic POSIX errnos on Windows differ from raw Winsock/Win32 errnos.
const (
	winTooManyOpenFiles syscall.Errno = 4
	wsaTooManyOpenFiles syscall.Errno = 10024
	wsaAddressInUse     syscall.Errno = 10048
	wsaAddressNotAvail  syscall.Errno = 10049
	wsaNoBuffers        syscall.Errno = 10055
)

func isLocalDialResourceErrno(errno syscall.Errno) bool {
	switch errno {
	case syscall.EADDRINUSE, syscall.EADDRNOTAVAIL, syscall.ENOBUFS, syscall.EMFILE, syscall.ENFILE,
		winTooManyOpenFiles, wsaTooManyOpenFiles, wsaAddressInUse, wsaAddressNotAvail, wsaNoBuffers:
		return true
	}
	return false
}
