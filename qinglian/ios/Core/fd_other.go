//go:build !darwin

package qcore

func tunnelFD() int32 { return -1 }
