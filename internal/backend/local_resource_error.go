package backend

import (
	"errors"
	"net"
	"syscall"
)

// IsLocalResourceError reports narrowly identified local dial resource failures.
// It does not classify remote refusal, timeout, DNS or HTTP response errors.
func IsLocalResourceError(err error) bool {
	var op *net.OpError
	if !errors.As(err, &op) || op == nil || op.Op != "dial" {
		return false
	}
	var dns *net.DNSError
	if errors.As(op.Err, &dns) {
		return false
	}
	var errno syscall.Errno
	return errors.As(op.Err, &errno) && isLocalDialResourceErrno(errno)
}
