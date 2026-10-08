//go:build !windows

package backend

import "syscall"

func isLocalDialResourceErrno(errno syscall.Errno) bool {
	switch errno {
	case syscall.EADDRINUSE, syscall.EADDRNOTAVAIL, syscall.ENOBUFS, syscall.EMFILE, syscall.ENFILE:
		return true
	}
	return false
}
