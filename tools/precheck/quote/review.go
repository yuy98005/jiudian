package main
import("os";"daxin-server/internal/auth";"time";"fmt";"net/http/httptest";"daxin-server/internal/draw";"daxin-server/internal/bet";"github.com/gin-gonic/gin";"gorm.io/gorm";"gorm.io/driver/postgres";"gorm.io/gorm/logger")
type fixture struct{}
func(fixture)ParseToken(s string)(int64,bool){return 1502,s=="fixture"}
func main(){
 db,e:=gorm.Open(postgres.Open(fmt.Sprintf("host=%s port=%s user=postgres dbname=review sslmode=disable",os.Getenv("PGHOST"),os.Getenv("PGPORT"))),&gorm.Config{Logger:logger.Default.LogMode(logger.Silent)});if e!=nil{panic(e)}
 odds,e:=bet.LoadOddsCatalog();if e!=nil{panic(e)}
 var stamp int64;fmt.Sscan(os.Args[1],&stamp)
 now:=func()time.Time{return time.Unix(stamp,0)}
 svc:=bet.NewService(db,odds,draw.NewService(draw.ReviewClock(now),nil));svc.SetClock(now)
 gin.SetMode(gin.TestMode);r:=gin.New();a:=auth.NewHandler(nil,"unused");a.SetBridgeStateFile(os.Getenv("DAXIN_STATE_FILE"));bet.NewHandler(svc,a,os.Getenv("DAXIN_SESSION_BRIDGE_SECRET")).RegisterRoutes(r)
 s:=httptest.NewServer(r);defer s.Close();fmt.Println(s.URL);fmt.Scanln()
}
