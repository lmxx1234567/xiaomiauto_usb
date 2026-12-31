"""Independent manufacturer pin and land checks; not a panel qualification."""
import pcbnew

def check(board,nets):
    def net(ref,pin,expected):
        assert nets[ref,str(pin)]=="/"+expected,(ref,pin,nets[ref,str(pin)])
    # Winstar ZIF drawing p3, SH1106 v2.6 table 1 and fig.15.
    for pin,expected in {
        2:"OLED_C1N",3:"OLED_C1P",4:"OLED_C2P",5:"OLED_C2N",6:"OLED_VDD2_3V8",
        8:"GND",9:"OLED_VDD1_3V0",10:"GND",11:"OLED_VDD1_3V0",12:"GND",13:"GND",
        14:"OLED_RESET_L",15:"GND",16:"GND",17:"GND",18:"OLED_SCL",19:"OLED_SDA",
        26:"OLED_IREF",27:"OLED_VCOMH",28:"OLED_VPP"
    }.items():net("J6",pin,expected)
    for pin in (1,7,20,21,22,23,24,25,29,30):
        assert nets["J6",str(pin)].startswith("unconnected-")
    for ref,pins in {
      "C35":("OLED_C1N","OLED_C1P"),"C36":("OLED_C2P","OLED_C2N"),
      "C37":("OLED_VDD1_3V0","GND"),"C38":("OLED_VDD2_3V8","GND"),
      "C39":("OLED_VCOMH","GND"),"C40":("OLED_VPP","GND"),
      "R39":("OLED_IREF","GND"),"R40":("CAN1_RX_M3","GND"),"R41":("CAN1_TX_M3","GND"),
      "R42":("SPI2_CLK_M1","GND"),"R43":("OLED_VDD1_3V0","OLED_RESET_L"),
      "R44":("OLED_VDD1_3V0","OLED_SCL"),"R45":("OLED_VDD1_3V0","OLED_SDA"),
      "R46":("OLED_VDD2_3V8","GND")
    }.items():
        for i,n in enumerate(pins,1):net(ref,i,n)
    for ref,pins in {
      "U7":{1:"SYS_5V_PROTECTED",2:"GND",3:"CAN1_RX_M3",5:"OLED_VDD1_3V0"},
      "U8":{1:"SYS_5V_PROTECTED",2:"GND",3:"CAN1_TX_M3",5:"OLED_VDD2_3V8"},
      "U9":{1:"I2C8_SDA_M1",2:"GND",3:"OLED_VDD1_3V0",4:"OLED_SDA",5:"OLED_SCL",
            6:"CAN1_TX_M3",7:"GPIO_VREF",8:"I2C8_SCL_M1"},
      "Q2":{1:"SPI2_CLK_M1",2:"GND",3:"OLED_RESET_L"},
      "J1":{24:"CAN1_RX_M3",34:"CAN1_TX_M3",31:"SPI2_CLK_M1",56:"I2C8_SCL_M1",58:"I2C8_SDA_M1"}
    }.items():
        for pin,n in pins.items():net(ref,pin,n)
    # No appliance/MCU feed to the pump output: only the local capacitor.
    assert {key for key,val in nets.items() if val=="/OLED_VPP"}=={("J6","28"),("C40","1")}
    assert {key for key,val in nets.items() if val=="/OLED_IREF"}=={("J6","26"),("R39","1")}
    f=board.FindFootprintByReference("J6")
    def vec(x,y):return pcbnew.VECTOR2I(pcbnew.FromMM(x),pcbnew.FromMM(y))
    assert f.GetOrientationDegrees()==0
    for i in range(1,31):
        p=f.FindPadByNumber(str(i));assert p.GetPosition()-f.GetPosition()==vec(-7.25+.5*(i-1),-1.85)
        assert p.GetSize()==vec(.3,1.3) and not p.IsOnLayer(pcbnew.F_Paste)
    paste=[p for p in f.Pads() if not p.GetNumber()]
    assert len(paste)==30 and all(p.IsOnLayer(pcbnew.F_Paste) and p.GetSize()==vec(.25,1.3) for p in paste)
    assert sorted((p.GetPosition()-f.GetPosition()).x for p in paste)==[vec(-7.25+.5*(i-1),0).x for i in range(1,31)]
    u=board.FindFootprintByReference("U9")
    for i in range(1,9):
        p=u.FindPadByNumber(str(i));assert p.GetPosition()-u.GetPosition()==vec(-1.55 if i<=4 else 1.55,-.75+.5*(i-1 if i<=4 else 8-i))
        assert p.GetSize()==vec(.85,.3)
    assert board.FindFootprintByReference("R39").GetValue()=="330k 1%"
    # Conservative current screen from display maker formula, actual IREF
    # voltage, contrast and tolerances still measured on the first article.
    assert (8.5-3)/(330e3*.99)<18.75e-6
    # Fit NOT approved: 3.3+-0.3 mm panel contacts vs 3.5 mm min socket.
    assert 3.3-.3<3.5
    print("OLED independent: 30-pin exact ZIF circuit, separate logic/pump, direction/level stages, land & stencil; mating length remains blocked.")
