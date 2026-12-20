package draw
import "time"
func ReviewClock(now func()time.Time)*LocalDrawSource{return &LocalDrawSource{now:now}}
