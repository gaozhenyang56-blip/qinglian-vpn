package main

import (
	"fmt"
	"github.com/sagernet/sing-box/experimental/libbox"
	"os"
)

func main() {
	for _, name := range os.Args[1:] {
		b, e := os.ReadFile(name)
		if e != nil {
			panic("fixture read failed")
		}
		if e := libbox.CheckConfig(string(b)); e != nil {
			panic(e)
		}
	}
	fmt.Println("Native core accepted all generated protocol/routing fixtures")
}
