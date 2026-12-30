// Isolated synthetic binary frame writer. No networking, queue or persistence.
package main

import (
	"encoding/binary"
	"fmt"
	"io"
	"os"
	"strconv"
	"strings"
)

func main() {
	if len(os.Args) != 5 {
		panic("arguments")
	}
	m := os.Args[2]
	width, err := strconv.Atoi(os.Args[3])
	if err != nil || (width != 1048576 && width != 4194304) {
		panic("width")
	}
	mode := os.Args[4]
	if mode != "packed" && mode != "segmented" {
		panic("mode")
	}
	if strings.IndexFunc(m, func(r rune) bool {
		return !(r >= 'A' && r <= 'Z' || r >= 'a' && r <= 'z' || r >= '0' && r <= '9' || strings.ContainsRune("+/=", r))
	}) >= 0 {
		panic("manifest")
	}
	src, e := os.Open(os.Args[1])
	if e != nil {
		panic(e)
	}
	defer src.Close()
	buf := make([]byte, width)
	var off uint64
	write := func(b []byte) {
		n, e := os.Stdout.Write(b)
		if e != nil || n != len(b) {
			panic("write")
		}
	}
	for {
		n, e := io.ReadFull(src, buf)
		if e != nil && e != io.EOF && e != io.ErrUnexpectedEOF {
			panic(e)
		}
		if n == 0 {
			break
		}
		header := []byte(fmt.Sprintf(`{"op":"put","manifest":"%s","name":"clip.mp4","offset":%d}`, m, off))
		prefix := make([]byte, 13)
		copy(prefix, []byte("XUB1\n"))
		binary.BigEndian.PutUint32(prefix[5:9], uint32(len(header)))
		binary.BigEndian.PutUint32(prefix[9:13], uint32(n))
		if mode == "packed" {
			frame := make([]byte, 0, 13+len(header)+n)
			frame = append(frame, prefix...)
			frame = append(frame, header...)
			frame = append(frame, buf[:n]...)
			write(frame)
		} else {
			write(prefix)
			write(header)
			write(buf[:n])
		}
		off += uint64(n)
		if e != nil {
			break
		}
	}
}
