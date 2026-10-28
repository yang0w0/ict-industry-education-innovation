package backend

import (
	"context"
	"errors"
	"fmt"
	"net"
	"net/url"
	"os"
	"syscall"
	"testing"
)

func localDialTestError(cause error) error {
	return fmt.Errorf("upstream request: %w", &url.Error{Op: "Post", URL: "http://127.0.0.1/v1/chat/completions", Err: &net.OpError{Op: "dial", Net: "tcp", Err: &os.SyscallError{Syscall: "connect", Err: cause}}})
}

func TestIsLocalResourceErrorRequiresExactDialErrno(t *testing.T) {
	for _, errno := range []syscall.Errno{syscall.EADDRINUSE, syscall.EADDRNOTAVAIL, syscall.ENOBUFS, syscall.EMFILE, syscall.ENFILE} {
		if !IsLocalResourceError(localDialTestError(errno)) {
			t.Fatalf("wrapped local dial errno not recognized: %v", errno)
		}
		if IsLocalResourceError(errno) || IsLocalResourceError(&net.OpError{Op: "read", Err: errno}) || IsLocalResourceError(&net.OpError{Op: "listen", Err: errno}) {
			t.Fatalf("non-dial resource errno misclassified: %v", errno)
		}
		// An errno elsewhere in a joined error is not the dial cause.
		if IsLocalResourceError(errors.Join(localDialTestError(syscall.ECONNREFUSED), errno)) {
			t.Fatalf("unrelated joined errno misclassified: %v", errno)
		}
	}
	for _, err := range []error{
		nil,
		localDialTestError(syscall.ECONNREFUSED),
		localDialTestError(syscall.ETIMEDOUT),
		localDialTestError(context.DeadlineExceeded),
		localDialTestError(context.Canceled),
		localDialTestError(&net.DNSError{Err: "no such host", IsNotFound: true}),
		localDialTestError(&net.DNSError{Err: "resolver failure", UnwrapErr: syscall.ENOBUFS}),
		localDialTestError(errors.New("address already in use: no buffer space available")),
		errors.New("HTTP 503"),
		&net.OpError{Op: "dial", Err: errors.New("too many open files")},
	} {
		if IsLocalResourceError(err) {
			t.Fatalf("non-local-resource error misclassified: %v", err)
		}
	}
}
