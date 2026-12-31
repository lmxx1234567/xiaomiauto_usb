"""Explicit local routes for the carrier's low-speed UI and buck switch node.

Keep endpoints physical, never route an unassigned net, and do not infer
USB/PCIe impedance rules here. Coordinates between endpoints are relative to
the carrier origin in mm.
"""
import pcbnew as p

def route_local(board):
    def pad(ref, number):
        matches = [x for x in board.FindFootprintByReference(ref).Pads()
                   if x.GetNumber() == number]
        assert matches, (ref, number)
        return min(matches,key=lambda x:x.GetPosition().x)

    def xy(x,y):
        return p.VECTOR2I(p.FromMM(100+x),p.FromMM(100+y))

    def tracks(net, layer, points, width):
        for i,j in zip(points,points[1:]):
            if i == j:
                continue
            t = p.PCB_TRACK(board)
            t.SetStart(i); t.SetEnd(j)
            t.SetWidth(p.FromMM(width)); t.SetLayer(layer)
            t.SetNet(net); board.Add(t)

    def via(net, point, small=False):
        v=p.PCB_VIA(board);v.SetPosition(point);v.SetWidth(p.FromMM(.45 if small else .6))
        v.SetDrill(p.FromMM(.2 if small else .3));v.SetViaType(p.VIATYPE_THROUGH)
        v.SetLayerPair(p.F_Cu,p.B_Cu);v.SetNet(net);board.Add(v)

    def route(start, end, corners=(), width=.2, layer=p.F_Cu):
        a, b = pad(*start), pad(*end)
        assert a.GetNetCode() == b.GetNetCode() > 0
        assert a.IsOnLayer(layer) and b.IsOnLayer(layer)
        assert not a.GetNetname().startswith("unconnected-")
        points = [a.GetPosition(), *[xy(x,y) for x,y in corners], b.GetPosition()]
        tracks(a.GetNet(),layer,points,width)

    # LED series resistors. Keep the indicators and light guide geometry.
    for resistor, led in (("R36","D7"), ("R37","D8"), ("R38","D9")):
        a,b = pad(resistor,"2"),pad(led,"2")
        x=p.ToMM(a.GetPosition().x)-100
        dx=p.ToMM(b.GetPosition().x-a.GetPosition().x)
        route((resistor,"2"),(led,"2"),((x,54-dx),))
    # Button filter and series resistor. The remaining GND/PWR are routed
    # separately once the reference plane and input network are defined.
    route(("R34","2"),("R35","1"),((99.51,52.0),(98.49,53.02)))
    route(("R35","1"),("C34","1"),((98.49,56.97),))
    route(("R35","2"),("D6","1"),((100.2,53.31),(100.2,51.75)))
    route(("R35","2"),("SW1","1"),((100.5,54.0),(101.575,52.925)))
    for num in ("1","2"):
        a,b=sorted((x for x in board.FindFootprintByReference("SW1").Pads() if x.GetNumber()==num),key=lambda x:x.GetPosition().x)
        assert a.GetNetCode()==b.GetNetCode()
        tracks(a.GetNet(),p.F_Cu,[a.GetPosition(),b.GetPosition()],.2)
    # Buck switch node directly joins SW and L2, not a long plane or via loop.
    # Short pad-width neck, then wider copper. Thermal/current test is open.
    sw=pad("U4","2");ind=pad("L2","1")
    assert sw.GetNetCode()==ind.GetNetCode()
    tracks(sw.GetNet(),p.F_Cu,[sw.GetPosition(),xy(89.65,42.0)],.3)
    tracks(sw.GetNet(),p.F_Cu,[xy(89.65,42.0),xy(90.55,42.0),ind.GetPosition()],.8)
    # The adjacent bypass cap and two input reservoir capacitors have
    # dedicated short, wide VIN paths; the two bulk caps have local vias.
    route(("U4","1"),("C24","1"),((88.72,42.52),),width=.3)
    route(("C24","1"),("C22","1"),((88.72,45.905),),width=.4)
    route(("C22","1"),("C23","1"),width=.8)
    # Output capacitance and DC sense are distinct from the switch node.
    route(("L2","2"),("C26","1"),((97.05,40.0),),width=.8)
    route(("C26","1"),("C27","1"),width=.8)
    # Small-signal feedback left of the regulator, away from SW and L2.
    route(("U4","6"),("R22","2"),((84.76,45.0),),width=.2)
    route(("R22","2"),("R23","1"))
    route(("R23","1"),("C25","2"),((83.51,48.97),))
    route(("R22","1"),("C25","1"),((81.5,45.99),(81.5,47.98)))
    route(("U4","5"),("R21","1"),((86.1,42.0),(86.1,39.89)))


    # Local ground via fanout to the candidate continuous L2/L3 reference
    # planes. Use ordinary plated through-hole vias, never via-in-pad.
    def gnd_via(ref, number, x, y, width=.2):
        a=pad(ref,number)
        assert a.GetNetname()=="/GND"
        q=xy(x,y)
        tracks(a.GetNet(),p.F_Cu,[a.GetPosition(),q],width)
        via(a.GetNet(),q)

    for ref,x,y in (("D7",79.25,55.2),("D8",85.25,55.2),
                    ("D9",91.25,55.2),("C34",99.48,58.1),
                    ("D6",106.25,49.0),("SW1",101.925,56.3)):
        gnd_via(ref,"2" if ref in ("C34","D6","SW1") else "1",x,y)

    for ref,pin,x,y,w in (
        ("U4","3",89.8,41.0,.3),
        ("C24","2",90.4,44.1,.3),
        ("C22","2",92.9,46,.6),
        ("C23","2",92.9,49,.6),
        ("C26","2",102.8,40,.6),
        ("C27","2",102.8,44,.6),
        ("R21","2",89.5,38.5,.2),
        ("R23","2",82.49,47.95,.2)
    ):
        gnd_via(ref,pin,x,y,w)
    # Feedback sense at the filtered output rail between the output caps. The bottom
    # side connection is separated from SW by two ground planes; it is not
    # a second power path. Formal loop stability verification remains open.
    sense_a,sense_b=pad("R22","1"),pad("C26","1")
    assert sense_a.GetNetCode()==sense_b.GetNetCode()
    sense=sense_a.GetNet()
    sa,sb=xy(82.49,43.8),xy(98.525,41.65)
    tracks(sense,p.F_Cu,[sense_a.GetPosition(),sa],.2)
    via(sense,sa);via(sense,sb)
    tracks(sense,p.B_Cu,[sa,xy(83,43.29),xy(96.885,43.29),sb],.2)

    # SSD power bank: route on the service side, reserving the two inner
    # layers for return paths. Four ordinary through vias share the transfer
    # (no via-in-pad). Current/temperature/voltage-drop validation is open.
    c27=pad("C27","1")
    ssd_power=c27.GetNet()
    bank=[xy(x,45.7) for x in (96.925,97.725,98.525,99.325)]
    tracks(ssd_power,p.F_Cu,[c27.GetPosition(),bank[2]],.8)
    for layer in (p.F_Cu,p.B_Cu):
        tracks(ssd_power,layer,bank,.8)
    for point in bank:
        via(ssd_power,point)
    # Decoupling branch on the connector's outer pin-row side.
    cp13=pad("C13","1")
    tracks(ssd_power,p.B_Cu,[bank[-1],xy(100.025,45.0),xy(100.025,30.0),pad("C12","1").GetPosition()],1.5)
    tracks(ssd_power,p.B_Cu,[xy(100.025,30.0),cp13.GetPosition()],.3)
    route(("C12","1"),("C11","1"),width=1.5,layer=p.B_Cu)
    # M-key socket supply fanout. Same-net adjacent pad groups are joined
    # outside their land areas; the control pins at y22–23 stay unconnected.
    for n in ("2","4","12","14","16","18","70","72","74"):
        a=pad("J5",n)
        assert a.GetNetCode()==c27.GetNetCode()
        y=p.ToMM(a.GetPosition().y)-100
        tracks(ssd_power,p.B_Cu,[a.GetPosition(),xy(87.1,y)],.3)
    tracks(ssd_power,p.B_Cu,[xy(87.1,17),xy(87.1,35.0)],1.5)
    tracks(ssd_power,p.B_Cu,[xy(100.025,38.2),xy(90.8,38.2)],1.5)
    tracks(ssd_power,p.B_Cu,[xy(90.8,38.2),xy(89.6,37.0),xy(89.1,37.0),xy(87.1,35.0)],1.)

    # Socket ground fanout outside the connector's actual contact lands.
    # Group contacts spaced closer than a standard via diameter; do not put
    # drilled holes in the solder pads. Each return is tied to both planes.
    def bottom_gnd(ref,num,x,y):
        a=pad(ref,num);assert a.GetNetname()=="/GND"
        q=xy(x,y)
        points=[a.GetPosition()]
        if ref=="J5" and abs(p.ToMM(a.GetPosition().y)-100-y)>.01:
            points.append(xy(98.05,p.ToMM(a.GetPosition().y)-100))
        tracks(a.GetNet(),p.B_Cu,[*points,q],.25)
        via(a.GetNet(),q)

    for num in ("57","51","45","39","33","27","21","15","9"):
        a=pad("J5",num)
        y=p.ToMM(a.GetPosition().y)-100
        bottom_gnd("J5",num,98.3,{"39":25.0,"33":28.0}.get(num,y))
    # Adjacent groups at the two ends share two conventional vias each.
    for group,ys in ((("75","73","71"),(16.6,17.9)),
                     (("3","1"),(34.65,35.55))):
        a=pad("J5",group[0]);g=a.GetNet()
        for num in group:
            a=pad("J5",num);y=p.ToMM(a.GetPosition().y)-100
            tracks(g,p.B_Cu,[a.GetPosition(),xy(98.3,y)],.25)
        tracks(g,p.B_Cu,[xy(98.3,y) for y in ys],.45)
        for y in ys: via(g,xy(98.3,y))
    for ref,x,y in (("C11",104.3,18),("C12",104.3,24),("C13",104.9,30)):
        bottom_gnd(ref,"2",x,y)

    # PCIe transmit pair, module connector to AC coupling capacitors.
    # 0.145 mm trace / 0.127 mm edge gap on the candidate 3313 stack.
    # Symmetric short land escapes; no signal vias or layer transitions.
    for pin,ref,sign in (("22","C9",1),("24","C10",-1)):
        a=pad("J2",pin);b=pad(ref,"1")
        assert a.GetNetCode()==b.GetNetCode()
        x=36.59
        points=[a.GetPosition(),xy(x+sign*.2,44.0),
                xy(x+sign*.136,44.064),xy(x+sign*.136,45.75),
                xy(x+sign*.55,46.164),b.GetPosition()]
        tracks(a.GetNet(),p.F_Cu,points,.145)

    # Receive pair: equal simultaneous translation before expanding to
    # the 0402 resistor lands, leaving room for the transmit pair.
    for pin,ref,sign in (("16","R8",1),("18","R9",-1)):
        a=pad("J2",pin);b=pad(ref,"1")
        assert a.GetNetCode()==b.GetNetCode()
        x=37.79
        points=[a.GetPosition(),xy(x+sign*.2,44.0),
                xy(x+.5+sign*.2,44.5),xy(x+.5+sign*.136,44.564),
                xy(x+.5+sign*.136,47.8),xy(x+.5+sign*.55,48.214),
                b.GetPosition()]
        tracks(a.GetNet(),p.F_Cu,points,.145)

    # Four SuperSpeed module-side pairs. Spread their pair centers while
    # still at 0.4 mm launch pitch; then converge to the nominal .252 mm
    # pitch on straight sections before a short symmetric land expansion.
    for n,refs,shift,center in (
        (10,("R3","R4"),-1.8,16.88),(16,("C1","C2"),-.6,18.08),
        (22,("R5","R6"),.6,19.28),(28,("C3","C4"),1.8,20.48)
    ):
        for i,ref in enumerate(refs):
            a,b=pad("J3",str(n+2*i)),pad(ref,"1")
            assert a.GetNetCode()==b.GetNetCode()
            sign=2*i-1
            x=11.48+abs(shift)
            points=[a.GetPosition(),xy(11.48,center+sign*.2),
                    xy(x,center+shift+sign*.2),
                    xy(x+.074,center+shift+sign*.126),
                    xy(15.2,center+shift+sign*.126),
                    xy(15.624,center+shift+sign*.55),b.GetPosition()]
            tracks(a.GetNet(),p.F_Cu,points,.125)
    for n in ("8","14","20","26","32"):
        a=pad("J3",n);assert a.GetNetname()=="/GND"
        q=xy(9.47,p.ToMM(a.GetPosition().y)-100)
        tracks(a.GetNet(),p.F_Cu,[a.GetPosition(),q],.15)
        via(a.GetNet(),q)
    # Adjacent CM4 grounds for PCIe launch. Four grounded plated vias in
    # the space between the two connector rows, not in solder lands.
    # Tent the through holes; assembly review of the mating cavity is open.
    for n in ("8","14","20","26"):
        a,b=pad("J2",n),pad("J2",str(int(n)-1))
        assert a.GetNetname()==b.GetNetname()=="/GND"
        q=xy(p.ToMM(a.GetPosition().x)-100,42.0)
        tracks(a.GetNet(),p.F_Cu,[a.GetPosition(),q,b.GetPosition()],.15)
        via(a.GetNet(),q)

    # Two latch-off eFuse branches. VIN and OUT escape the elongated
    # central lands at opposite ends to keep the narrow neck short.
    # This is an independent bench source, not a USB VBUS supply path.
    for x,u,rs,rc,cs,d in ((91,"U2",13,24,14,"D4"),(73,"U3",17,25,18,"D5")):
        r=[f"R{rs+i}" for i in range(4)]
        c=[f"C{cs+i}" for i in range(4)]
        a,b=pad(u,"5"),pad(c[0],"1")
        assert a.GetNetCode()==b.GetNetCode()
        tracks(a.GetNet(),p.F_Cu,[a.GetPosition(),xy(x-.25,6.4)],.3)
        tracks(a.GetNet(),p.F_Cu,[xy(x-.25,6.4),b.GetPosition()],.65)
        a=pad(u,"6");b=pad(c[2],"1")
        assert a.GetNetCode()==b.GetNetCode()
        tracks(a.GetNet(),p.F_Cu,[a.GetPosition(),xy(x+.25,9.65)],.3)
        tracks(a.GetNet(),p.F_Cu,[xy(x+.25,9.65),b.GetPosition()],.8)
        route((c[2],"1"),(d,"1"),width=.8)
        route((c[2],"1"),(c[3],"1"),((x+.25,12.25),(x+1,11.5)),width=.45)
        route((u,"1"),(r[1],"1"),((x-1.5,7.3),(x-2.49,6.31),(x-2.8,6)),width=.15)
        route((r[1],"1"),(r[0],"2"),width=.15)
        route((u,"2"),(r[2],"1"),((x-3.265,7.775),),width=.15)
        route((r[2],"1"),(f"R{rc}","2"),width=.15)
        route((u,"9"),(r[3],"1"),((x+1.6,7.775),(x+2.49,6.885)),width=.15)
        route((u,"7"),(c[1],"1"),((x+1.72,8.875),(x+2.345,9.5)),width=.15)
        # Pin 7's L-shaped copper is reached through its outer side.
        gnd_via(u,"4",x-1.5,9.4,.18)
        gnd_via(u,"8",x+1.8,8.225,.18)
        for ref,n,dx,y,w in (
            (c[0],"2",-1.8,5.5-.9,.3),
            (c[1],"2",3.48,8.7,.2),
            (c[2],"2",3.2,15.0,.6),
            (c[3],"2",3.48,12.4,.2),
            (d,"2",-4.7,15.0,.6),
            (r[1],"2",-5.35,6,.2),
            (r[2],"2",-5.35,8,.2),
            (r[3],"2",4.35,6.5,.2),
        ):
            gnd_via(ref,n,x+dx,y,w)
        # Local ground vias tie the surge clamp and bypass caps to L2/L3.

    # Feed the first eFuse from the dedicated EVT input pad. There is no
    # copper path between USB VBUS and this rail.
    a=pad("TP1","1");raw=a.GetNet()
    tracks(raw,p.F_Cu,[a.GetPosition(),xy(98.25,3.25),xy(90.75,3.25)],2.0)
    tracks(raw,p.F_Cu,[xy(90.75,3.25),pad("C14","1").GetPosition()],.9)
    # UV and OV dividers reference the same raw input without passing the
    # high-current path through either resistor landing.
    tracks(raw,p.F_Cu,[xy(90.75,3.25),xy(89.75,2.25),xy(87.24,2.25),
                      pad("R13","1").GetPosition()],.25)
    route(("R13","1"),("R24","1"),((84.5,4),(84.5,10)),width=.25)
    # Ground supply pad: four standard plated-through connections.
    a=pad("TP2","1")
    ground_bank=[xy(102.6,y) for y in (10.5,11.5,12.5,13.5)]
    for q in ground_bank:
        tracks(a.GetNet(),p.F_Cu,[xy(103.2,p.ToMM(q.y)-100),q],.65)
        via(a.GetNet(),q)

    # Protected output branches to the second eFuse and auxiliary loads.
    # Use paired short via banks to reduce barrel resistance.
    def power_bank(net,points,layer,width=.8):
        pts=[xy(*q) for q in points]
        tracks(net,layer,pts,width)
        for q in pts: via(net,q)
        return pts
    sys=pad("U2","6").GetNet()
    out=power_bank(sys,[(89.65,12.1),(90.45,12.1),(91.25,12.1)],p.F_Cu)
    inp=power_bank(sys,[(72.75,3.8),(73.55,3.8),(74.35,3.8)],p.F_Cu)
    tracks(sys,p.F_Cu,[pad("C18","1").GetPosition(),inp[0]],.8)
    tracks(sys,p.B_Cu,out,.8);tracks(sys,p.B_Cu,inp,.8)
    tracks(sys,p.B_Cu,[out[0],xy(81.0,12.1),xy(81,5.2),xy(79.6,3.8),inp[-1]],2.0)
    tracks(sys,p.F_Cu,[inp[0],xy(71.75,2.8),xy(66,2.8),xy(66,9.0),
                     pad("R25","1").GetPosition()],.25)
    # Module presence-gated 5 V output goes to all six adjacent J1 supply
    # lands. The only front-layer narrow sections are the contact fanout.
    som=pad("U3","6").GetNet()
    b1=power_bank(som,[(71.65,12.1),(72.45,12.1),(73.25,12.1)],p.F_Cu)
    b2=power_bank(som,[(23.59,3.8),(24.39,3.8),(25.19,3.8)],p.F_Cu)
    tracks(som,p.B_Cu,b1,.8);tracks(som,p.B_Cu,b2,.8)
    tracks(som,p.B_Cu,[b1[0],xy(25,12.1),xy(23.59,10.69),xy(23.59,4.6),b2[0]],3.0)
    tracks(som,p.F_Cu,[xy(23.59,4.5),xy(25.59,4.5)],.7)
    for n in (77,79,81,83,85,87):
        a=pad("J1",str(n));assert a.GetNetCode()==som.GetNetCode()
        tracks(som,p.F_Cu,[a.GetPosition(),xy(p.ToMM(a.GetPosition().x)-100,4.5)],.18)
    tracks(som,p.F_Cu,[b2[0],xy(23.59,4.5)],.6)
    tracks(som,p.F_Cu,[b2[-1],xy(25.19,4.5)],.6)

    # Protected 5 V trunk to the SSD converter, rather than routing 5 V
    # through the module or the USB connector. Keep the sense tap on B.Cu
    # at y43.29 separated from the supply trunk.
    buckbank=power_bank(sys,[(86.5,49),(87.3,49)],p.F_Cu)
    tracks(sys,p.F_Cu,[buckbank[-1],pad("C23","1").GetPosition()],.8)
    tracks(sys,p.B_Cu,buckbank,.8)
    tracks(sys,p.B_Cu,[xy(81,12.1),xy(81,36),xy(80,37),xy(80,48.5),
                      xy(81.8,50.3),xy(85.2,50.3),buckbank[0]],2.0)
    # Low-current display supplies bypass beside each regulator.
    for c,u,q,supply_y in (("C41","U7",(74.0,23.5),23.5),
                            ("C42","U8",(84.5,19.5),19.5)):
        a=pad(c,"1");v=xy(*q)
        tracks(sys,p.F_Cu,[a.GetPosition(),v],.35);via(sys,v)
        tracks(sys,p.B_Cu,[v,xy(81,supply_y)],.35)
    route(("C41","1"),("U7","1"),((75.05,21.5),(78.813,21.5)),width=.35)
    route(("C42","1"),("U8","1"),((86.05,20.6),(87.413,20.6)),width=.35)
    gnd_via("C41","2",77.0,24.4,.3)
    gnd_via("C42","2",88.7,19.5,.3)
    # Presence FET gates the second eFuse UV divider. The gate circuit is
    # pulled high by R32 and only sinks through the module-presence strap.
    route(("Q1","2"),("C41","1"),width=.3)
    route(("Q1","1"),("R32","2"),width=.2)
    route(("R32","2"),("R33","1"),width=.2)
    a=pad("R32","1");q=xy(70.0,19)
    tracks(sys,p.F_Cu,[a.GetPosition(),q],.25);via(sys,q)
    tracks(sys,p.B_Cu,[q,xy(74,19),xy(76,21),xy(76,23.5)],.25)
    # Switched UV sense supply runs over the low-current control side,
    # neither directly to the raw supply nor to an always-on ground.
    a,b=pad("Q1","3"),pad("R17","1");n=a.GetNet()
    q1,q2=xy(78.5,20),xy(67.2,4)
    tracks(n,p.F_Cu,[a.GetPosition(),q1],.2);via(n,q1)
    tracks(n,p.F_Cu,[q2,b.GetPosition()],.2);via(n,q2)
    hop1,hop2=xy(65.2,14),xy(65.2,10.0)
    via(n,hop1);via(n,hop2)
    tracks(n,p.B_Cu,[q1,xy(78.5,15.5),xy(77,14),hop1],.2)
    tracks(n,p.F_Cu,[hop1,hop2],.2)
    tracks(n,p.B_Cu,[hop2,xy(66.7,9),xy(66.7,4.5),q2],.2)
    # Module presence and SSD power-enable controls: actual named contacts
    # only, no inferred straps or externally driven module outputs.
    a,b=pad("J3","92"),pad("R33","2");n=a.GetNet()
    assert a.GetNetCode()==b.GetNetCode()
    qa,qb=xy(26,35.48),xy(69.9,22)
    tracks(n,p.F_Cu,[a.GetPosition(),xy(12.8,33.08),xy(15.2,35.48),qa],.15);via(n,qa)
    tracks(n,p.F_Cu,[qb,b.GetPosition()],.2);via(n,qb)
    tracks(n,p.B_Cu,[qa,xy(29.9,31.58),xy(59.5,31.58),xy(69.08,22),qb],.2)
    # Move the low-speed enable to the service layer locally to reserve
    # an uninterrupted front-layer eastbound PCIe corridor.
    a,b=pad("J3","76"),pad("R21","1");n=a.GetNet()
    qa,qb=xy(58.5,33.9),xy(77,39.5)
    tracks(n,p.F_Cu,[a.GetPosition(),xy(13.5,29.88),xy(17.52,33.9),qa],.2)
    via(n,qa);via(n,qb)
    tracks(n,p.B_Cu,[qa,xy(63,33.9),xy(68.6,39.5),qb],.2)
    tracks(n,p.F_Cu,[qb,xy(86.49,39.5),b.GetPosition()],.2)

    # Return contacts adjacent to J1's 5 V bank. These ordinary vias are
    # outside the pads in the connector cavity; mating clearance/tenting
    # must be checked with the selected connector and module.
    for n,m in ((71,74),(65,66),(59,60),(53,52),(43,42),(33,32),(23,22),(13,14),(7,8),(1,2)):
        a,b=pad("J1",str(n)),pad("J1",str(m))
        assert a.GetNetname()==b.GetNetname()=="/GND"
        q=xy((p.ToMM(a.GetPosition().x+b.GetPosition().x)/2)-100,7.93)
        tracks(a.GetNet(),p.F_Cu,[a.GetPosition(),q,b.GetPosition()],.15)
        via(a.GetNet(),q)
    gnd_via("J1","98",21.59,7.93,.15)

    # A-row pair-local TVS placement: TX at the upper edge and RX at
    # the lower edge leave a straight central route for USB2/CC/VBUS.
    # Unused channels and flow-through pads remain explicitly unconnected.
    for pins,ref,pins_a,pins_b,cy in (
        (("A2","A3"),"D1",("4","5"),("7","6"),49.75),
        (("A10","A11"),"D10",("1","2"),("10","9"),54.25),
    ):
        for i,(pin,io,nc) in enumerate(zip(pins,pins_a,pins_b)):
            sign=2*i-1; a=pad("J4",pin);t=pad(ref,io);u=pad(ref,nc)
            assert a.GetNetCode()==t.GetNetCode()==u.GetNetCode()
            tracks(a.GetNet(),p.F_Cu,[a.GetPosition(),xy(8.5,cy+sign*.25),
                xy(8.624,cy+sign*.126),xy(11.4,cy+sign*.126),
                xy(11.524,cy+sign*.25),t.GetPosition(),u.GetPosition(),
                xy(13.6,cy+sign*.25),xy(14.5,cy+sign*.4)],.125)
            via(a.GetNet(),xy(14.5,cy+sign*.4))
    gnd_via("D1","3",10.65,49.0,.2)
    gnd_via("D1","8",13.55,49.0,.2)
    gnd_via("D10","3",10.65,55.0,.2)
    gnd_via("D10","8",13.55,55.0,.2)
    import math
    half=.126*math.sqrt(2)

    # Two A-row SuperSpeed pairs use a continuous B.Cu channel between
    # the module launch via pair and the connector/TVS via pair. Preserve
    # the two uninterrupted ground reference layers. The 45-degree bevels
    # use true normal offset, not a fixed X/Y pitch through diagonal bends.
    def chamfer(points,r=.8):
        result=[points[0]]
        for a,b,c in zip(points,points[1:],points[2:]):
            def toward(a,b,t):
                d=math.hypot(b[0]-a[0],b[1]-a[1])
                return (a[0]+(b[0]-a[0])*t/d,a[1]+(b[1]-a[1])*t/d)
            result.extend((toward(b,a,r),toward(b,c,r)))
        return [*result,points[-1]]
    def offset(points,d):
        normals=[]
        for a,b in zip(points,points[1:]):
            dx,dy=b[0]-a[0],b[1]-a[1]; length=math.hypot(dx,dy)
            normals.append((-dy/length,dx/length))
        result=[(points[0][0]+d*normals[0][0],points[0][1]+d*normals[0][1])]
        for (x,y),a,b in zip(points[1:-1],normals,normals[1:]):
            k=d/(1+a[0]*b[0]+a[1]*b[1])
            result.append((x+k*(a[0]+b[0]),y+k*(a[1]+b[1])))
        return [*result,(points[-1][0]+d*normals[-1][0],points[-1][1]+d*normals[-1][1])]
    def length(points):
        return sum(math.hypot(a[0]-b[0],a[1]-b[1]) for a,b in zip(points,points[1:]))
    def equalize_vertical(points,extra,side):
        # A bounded 45-degree detour on the shorter conductor only. The
        # spacing discontinuity is explicitly included in the SI review.
        index=max((i for i,(a,b) in enumerate(zip(points,points[1:]))
                   if abs(a[0]-b[0])<1e-6),key=lambda i:abs(points[i+1][1]-points[i][1]))
        x,y=points[index]; ymax=points[index+1][1]
        assert ymax>y+6
        excursion=extra/(2*(math.sqrt(2)-1))
        mid=(y+ymax)/2
        return [*points[:index+1],(x,mid-1-excursion),
                (x+side*excursion,mid-1),(x+side*excursion,mid+1),
                (x,mid+1+excursion),*points[index+1:]]
    for refs,cy,vx,cx,dy,start_side,p_sign in (
        (("C1","C2"),17.48,22.0,19.5,49.75,-1,1),
        (("R5","R6"),19.88,20.5,22.5,54.25,1,-1),
    ):
        # F.Cu straight/symmetric land-to-via escapes.
        for i,ref in enumerate(refs):
            a=pad(ref,"2"); sign=2*i-1
            q=xy(vx,cy+sign*.4)
            tracks(a.GetNet(),p.F_Cu,[a.GetPosition(),xy(vx-.45,cy+sign*.55),
                   xy(vx-.3,cy+sign*.4),q],.125)
            via(a.GetNet(),q)
        # Coupled route begins/ends after a symmetric via-pitch transition.
        if refs==("R5","R6"):
            center=chamfer([(vx+start_side*.274,cy),(cx,cy),
                (cx,51.25),(15.55,51.25),(15.55,dy),(14.774,dy)],.3)
        else:
            center=chamfer([(vx+start_side*.274,cy),(cx,cy),(cx,dy),(14.774,dy)])
        paths=[offset(center,p_sign*.126),offset(center,-p_sign*.126)]
        if abs(length(paths[0])-length(paths[1]))>.0005:
            short=min(range(2),key=lambda i:length(paths[i]))
            # The shorter vertical conductor lies to the west in RX2.
            assert refs==("R5","R6")
            paths[short]=equalize_vertical(paths[short],abs(length(paths[0])-length(paths[1])),1 if short==0 else -1)
        assert abs(length(paths[0])-length(paths[1]))<.0005
        for i,ref in enumerate(refs):
            a=pad(ref,"2"); sign=2*i-1
            end_sign=sign if refs==("C1","C2") else -sign
            tracks(a.GetNet(),p.B_Cu,[xy(vx,cy+sign*.4),*[xy(*z) for z in paths[i]],
                   xy(14.5,dy+end_sign*.4)],.125)
        # Adjacent ground transitions return through both inner planes.
        g=pad("D1","3").GetNet()
        via(g,xy(vx+.75,cy) if start_side==-1 else xy(vx,cy-1.2))
    via(pad("D1","3").GetNet(),xy(14.5,48.5))


    # B-row connector pads sit in the staggered inner row. The footprint
    # forbids copper/vias under the body, so escape BETWEEN the rows using
    # four 0.20/0.45 mm mechanical vias (no via-in-pad). D2 on B.Cu avoids
    # a third signal-layer transition at a top TVS; tenting/assembly remain open.
    for pins,dio,other,cy,dy in (
        (("B11","B10"),("5","4"),("6","7"),50.0,51.75),
        (("B3","B2"),("2","1"),("9","10"),54.0,53.25),
    ):
        for i,(pin,d,o) in enumerate(zip(pins,dio,other)):
            sign=2*i-1;a=pad("J4",pin); t=pad("D2",d); u=pad("D2",o)
            assert a.GetNetCode()==t.GetNetCode()==u.GetNetCode()
            q=xy(7.025,cy+sign*.3)
            tracks(a.GetNet(),p.F_Cu,[a.GetPosition(),xy(6.75,cy+sign*.25),q],.125)
            via(a.GetNet(),q,small=True)
            x=7.025+.3-half; d=abs(dy-cy)
            tracks(a.GetNet(),p.B_Cu,[q,xy(x,cy+sign*half),
                xy(x+d,dy+sign*half),xy(x+d+.25-half,dy+sign*.25),
                t.GetPosition(),u.GetPosition()],.125)
    # Join the two adjacent ground contacts and stitch the return between
    # the staggered rows without entering the connector's body keepout.
    for a,b,y in (("A1","B12",48.9),("A12","B1",55.1)):
        g=pad("J4",a).GetNet();q=xy(7.025,y)
        tracks(g,p.F_Cu,[pad("J4",b).GetPosition(),q,pad("J4",a).GetPosition()],.2)
        via(g,q)
    # A short low-inductance return on each side of the TVS package.
    for num,x in (("3",9.1),("8",11.2)):
        a=pad("D2",num);q=xy(x,52.5)
        tracks(a.GetNet(),p.B_Cu,[a.GetPosition(),q],.2);via(a.GetNet(),q)

    for refs,ends,cy,vx,dy,turns,start_side,p_sign,r in (
        (("R3","R4"),("6","7"),15.08,18.6,51.75,
         [(11.8,15.08),(11.8,51.75)],-1,1,.6),
        (("C3","C4"),("10","9"),22.28,17.9,53.25,
         [(18.65,22.28),(18.65,23.8),(13.8,23.8),(13.8,46.5),(12.7,47.6),(12.7,53.25)],1,-1,.25),
    ):
        for i,ref in enumerate(refs):
            a=pad(ref,"2");sign=2*i-1
            q=xy(vx,cy+sign*.4)
            tracks(a.GetNet(),p.F_Cu,[a.GetPosition(),xy(vx-.45,cy+sign*.55),
                   xy(vx-.3,cy+sign*.4),q],.125);via(a.GetNet(),q)
        center=chamfer([(vx+start_side*.274,cy),*turns,(10.75,dy)],r)
        paths=[offset(center,p_sign*.126),offset(center,-p_sign*.126)]
        if abs(length(paths[0])-length(paths[1]))>.0005:
            short=min(range(2),key=lambda i:length(paths[i]))
            assert refs==("C3","C4") and short==1
            paths[short]=equalize_vertical(paths[short],abs(length(paths[0])-length(paths[1])),-1)
        assert abs(length(paths[0])-length(paths[1]))<.0005
        for i,(ref,end) in enumerate(zip(refs,ends)):
            a=pad(ref,"2");b=pad("D2",end);assert a.GetNetCode()==b.GetNetCode()
            sign=2*i-1
            end_sign=sign if refs==("R3","R4") else -sign
            tracks(a.GetNet(),p.B_Cu,[xy(vx,cy+sign*.4),*[xy(*z) for z in paths[i]],
                   xy(10.626,dy+end_sign*.25),b.GetPosition()],.125)
        g=pad("D2","3").GetNet()
        via(g,xy(vx+.75,cy) if start_side==-1 else xy(vx,cy-1.2))

    # Join both staggered VBUS lands per orientation, then independently
    # escape duplicate USB2 contacts. No signal or power via is in a solder
    # landing. VBUS remains sense-only; four contacts are not yet all joined.
    for a,c,y in (("A4","B9",50.75),("A9","B4",53.25)):
        n=pad("J4",a).GetNet()
        tracks(n,p.F_Cu,[pad("J4",c).GetPosition(),xy(7.05,y),pad("J4",a).GetPosition()],.18)
    # D+ and D- both have two fine plated transitions on the inner row.
    for inner,outer,first,last,corners in (
        ("B6","A6",(7.11,52.22),(7.765,52.0),()),
        ("B7","A7",(7.04,51.65),(8.4,52.0),((7.66,51.52),(8.15,51.52))),
    ):
        a,b=pad("J4",inner),pad("J4",outer);n=a.GetNet()
        tracks(n,p.F_Cu,[a.GetPosition(),xy(*first)],.125)
        via(n,xy(*first),small=True);via(n,xy(*last),small=True)
        tracks(n,p.B_Cu,[xy(*first),*[xy(*z) for z in corners],xy(*last)],.125)
        tracks(n,p.F_Cu,[xy(*last),b.GetPosition()],.125)
    # Staggered CC2 inner-row exit between the joined VBUS and D+ lands.
    n=pad("J4","B5").GetNet()
    qa,qb=xy(6.975,52.8),xy(8.45,52.6)
    tracks(n,p.F_Cu,[pad("J4","B5").GetPosition(),qa],.15);via(n,qa,small=True)
    tracks(n,p.B_Cu,[qa,xy(7.3,52.65),xy(8.2,52.65),qb],.15);via(n,qb,small=True)
    qc,qd=xy(13.4,52.77),xy(15.4,56.0)
    tracks(n,p.F_Cu,[qb,xy(8.95,53.1),xy(13.07,53.1),qc],.15);via(n,qc);via(n,qd)
    tracks(n,p.B_Cu,[qc,xy(13.7,53.07),xy(13.7,53.95),xy(12.9,54.75),xy(12.9,55.5),
                   xy(13.4,56.0),qd],.15)
    tracks(n,p.F_Cu,[qd,pad("U10","5").GetPosition()],.15)
    # CC1 receiver exit uses the corridor between the bias and CC2
    # return vias. The remaining long route arrives on B.Cu.
    n=pad("U10","4").GetNet()
    qp=xy(15.0,55.4)
    tracks(n,p.F_Cu,[pad("U10","4").GetPosition(),xy(16.0,55.4),xy(15.9,55.5),
                   xy(15.4,55.5),xy(15.3,55.4),qp],.15);via(n,qp)
    qr=xy(13.6,50.75)
    tracks(n,p.F_Cu,[pad("J4","A5").GetPosition(),xy(8.25,51.0),xy(8.3,50.95),xy(13.0,50.95),qr],.15)
    via(n,qr)
    tracks(n,p.B_Cu,[qr,xy(14.0,51.15),xy(14.0,54.75),xy(14.1,54.95),
                   xy(14.1,55.4),qp],.15)
    # Lower connector VBUS group reaches the local input sense capacitor.
    # Sense-only 0.18 mm route; not rated to feed appliance/SSD power.
    n=pad("J4","A9").GetNet()
    qv=xy(13.295,53.45)
    tracks(n,p.F_Cu,[pad("J4","A9").GetPosition(),xy(13.0,53.5),qv],.18);via(n,qv,small=True)
    n=pad("J4","A4").GetNet()
    qtop=xy(9.2,50.45)
    tracks(n,p.F_Cu,[pad("J4","A4").GetPosition(),xy(8.15,50.5),qtop],.18)
    via(n,qtop,small=True)
    # Join both connector VBUS groups to the local OVP input with a
    # shared, sense-only trunk (no duplicate closed copper loops). A standard
    # via on the existing input neck bypasses the adjacent LDO-output trace.
    qin,qm,qjoin=xy(16.8,47.6),xy(14.9,47.6),xy(10.9,47.6)
    tracks(n,p.F_Cu,[xy(16.8,47.3),qin],.18);via(n,qin);via(n,qm);via(n,qjoin)
    tracks(n,p.B_Cu,[qin,xy(16.6,47.8),xy(15.1,47.8),qm],.18)
    tracks(n,p.F_Cu,[qm,xy(13.7,47.9),xy(13.4,47.6),qjoin],.18)
    tracks(n,p.B_Cu,[qjoin,xy(10.4,48.1),xy(9.6,48.1),xy(9.2,48.5),qtop],.18)
    tracks(n,p.B_Cu,[xy(10.9,47.6),xy(9.3,47.6),xy(8.6,46.9),xy(6.1,46.9),xy(6.1,47.0),xy(6.0,47.1),xy(6.0,56.9),xy(6.1,57.0),xy(6.1,57.1),xy(8.6,57.1),xy(10.2,55.5),xy(10.4,55.5),xy(10.5,55.6),xy(10.8,55.6),xy(10.9,55.5),xy(11.0,55.5),xy(13.1,53.4),xy(13.3,53.4),qv],.15)
    raw_usb2=[
        [(7.765, 51.5), (8.3, 51.5), (8.8, 51.749), (11.4, 51.749), (11.5, 51.649), (11.9, 51.649), (12.0, 51.749), (13.545062958289837, 51.749), (13.898652487279744, 51.895461578420736), (15.479538421579266, 53.47634751272025), (15.626, 53.82993704171016), (15.626, 54.16780909114099), (15.73219090885901, 54.274), (16.0, 54.274), (16.4, 54.2)],
        [(8.4, 52.0), (8.8, 52.001), (13.494937041710163, 52.001), (13.755905953947412, 52.109096862806425), (15.265903137193577, 53.61909404605258), (15.374, 53.880062958289834), (15.374, 54.27219090885901), (15.627809091140989, 54.525999999999996), (16.0, 54.525999999999996), (16.4, 54.6)],
    ]
    for k,path in enumerate(raw_usb2,1):
        n=pad("U10",str(k)).GetNet()
        tracks(n,p.F_Cu,[xy(*z) for z in path],.125)

    # PCIe reference clock to the M-key socket. A single standard PTH
    # transition per conductor lands in the cavity between the socket rows,
    # outside every solder pad. The two continuous ground planes are retained.
    # The connector launch and phase discontinuity need SI and DFM review.
    pitch=.295
    halfclk=pitch/2
    center=chamfer([(38.99,44.4),(38.99,45.4),(47.5,45.4),
                    (55.2,34.7),(87.5,34.7),(89.8,32.4),(90.426,32.4)],.26)
    front=[offset(center,-halfclk),offset(center,halfclk)]
    backcenter=chamfer([(90.974,32.4),(91.7,32.4),(91.7,22.0),
                        (95.8,22.0)],.3)
    back=[offset(backcenter,-halfclk),offset(backcenter,halfclk)]
    for k,pin,end in ((0,"10","55"),(1,"12","53")):
        sign=2*k-1
        a,b=pad("J2",pin),pad("J5",end)
        assert a.GetNetCode()==b.GetNetCode()
        front[k]=[(p.ToMM(a.GetPosition().x)-100,p.ToMM(a.GetPosition().y)-100),
                  (38.99-sign*.2,44.0),*front[k],(90.7,32.4+sign*.4)]
        back[k]=[(90.7,32.4+sign*.4),*back[k],
                 (96.1,22.0+sign*.25),
                 (p.ToMM(b.GetPosition().x)-100,p.ToMM(b.GetPosition().y)-100)]
    # Correct the geometric offset of the coupled bends with a bounded
    # single-conductor detour on a long straight section.
    lengths=[length(f)+length(g) for f,g in zip(front,back)]
    short=min(range(2),key=lambda i:lengths[i])
    extra=max(lengths)-min(lengths)
    index=max((i for i,(a,b) in enumerate(zip(front[short],front[short][1:]))
               if abs(a[1]-b[1])<1e-6),key=lambda i:abs(front[short][i+1][0]-front[short][i][0]))
    x,y=front[short][index];endx=front[short][index+1][0]
    assert endx-x>8
    e=extra/(2*(math.sqrt(2)-1))
    side=-1 if short==0 else 1
    mid=(x+endx)/2
    front[short]=[*front[short][:index+1],(mid-1-e,y),(mid-1,y+side*e),
                  (mid+1,y+side*e),(mid+1+e,y),*front[short][index+1:]]
    assert abs(sum(map(length,(front[0],back[0])))-sum(map(length,(front[1],back[1]))))<.001
    for (pin,end),f,g in zip((("10","55"),("12","53")),front,back):
        n=pad("J2",pin).GetNet()
        tracks(n,p.F_Cu,[xy(*q) for q in f],.115)
        via(n,xy(*f[-1]))
        tracks(n,p.B_Cu,[xy(*q) for q in g],.115)
    via(pad("J5","57").GetNet(),xy(90.7,31.3))

    # Socket-side PCIe lanes: retain the matched module launches, route the
    # downstream nets on the component side, and enter the socket between its
    # two rows after ONE matched through-via transition per conductor.
    for refs,pins,front_center,via_center,back_center in (
        (("C9","C10"),("49","47"),
         [(36.59,47.894),(36.59,53.0),(54.0,53.0),
          (66.0,37.3),(86.8,37.3),(89.3,34.8),(92.526,34.8)],
         (92.8,34.8),[(93.074,34.8),(93.3,34.8),(93.3,23.5),(95.8,23.5)]),
        (("R8","R9"),("43","41"),
         [(38.29,50.424),(38.29,51.3),(49.0,51.3),
          (58.3,36.0),(87.1,36.0),(89.5,33.6),(94.326,33.6)],
         (94.6,33.6),[(94.874,33.6),(95.1,33.6),(95.1,25.0),(95.8,25.0)]),
    ):
        center=chamfer(front_center,.24)
        # The bottom fanout needs smaller chamfers on very short straights.
        centerb=chamfer(back_center,.09)
        half=.136
        front=[offset(center,-half),offset(center,half)]
        back=[offset(centerb,-half),offset(centerb,half)]
        for k,(ref,pin) in enumerate(zip(refs,pins)):
            sign=2*k-1
            a,b=pad(ref,"2"),pad("J5",pin)
            assert a.GetNetCode()==b.GetNetCode()
            front[k]=[(p.ToMM(a.GetPosition().x)-100,p.ToMM(a.GetPosition().y)-100),*front[k],
                      (via_center[0],via_center[1]+sign*.4)]
            by=back_center[-1][1]
            back[k]=[(via_center[0],via_center[1]+sign*.4),*back[k],
                     (96.1,by+sign*.25),(p.ToMM(b.GetPosition().x)-100,p.ToMM(b.GetPosition().y)-100)]
        lengths=[length(f)+length(g) for f,g in zip(front,back)]
        short=min(range(2),key=lambda i:lengths[i])
        extra=max(lengths)-min(lengths)
        # Use a source-side horizontal clear section rather than disturbing
        # neighboring lanes in the central matched bundle.
        ix=max((i for i,(a,b) in enumerate(zip(front[short],front[short][1:]))
                if abs(a[1]-b[1])<1e-6 and b[0]<55.0),
               key=lambda i:abs(front[short][i+1][0]-front[short][i][0]))
        x,y=front[short][ix];endx=front[short][ix+1][0]
        e=extra/(2*(math.sqrt(2)-1))
        side=-1 if short==0 else 1
        # Characterize the phase bump, don't assume homogeneous impedance.
        mid=(x+endx)/2
        assert endx-x>2+2*e
        front[short]=[*front[short][:ix+1],(mid-1-e,y),(mid-1,y+side*e),
                      (mid+1,y+side*e),(mid+1+e,y),*front[short][ix+1:]]
        assert abs(sum(map(length,(front[0],back[0])))-sum(map(length,(front[1],back[1]))))<.001
        for ref,f,g in zip(refs,front,back):
            n=pad(ref,"2").GetNet()
            tracks(n,p.F_Cu,[xy(*q) for q in f],.145)
            via(n,xy(*f[-1]))
            tracks(n,p.B_Cu,[xy(*q) for q in g],.145)
        via(pad("J5","57").GetNet(),xy(via_center[0],via_center[1]+(1.1 if refs[0]=="C9" else 1.3)))

    # USB2 after the protected SBU FETs: route the two lines together
    # on the top face to the selected common-mode filter. Move the VBUS
    # sense resistor beside its own caps, not through the signal corridor.
    center=chamfer([(19.7,54.4),(24.6,54.4),(24.6,46.5),(25.8,46.5)],.38)
    for i,(u,l) in enumerate((("15","1"),("14","2"))):
        sign=2*i-1
        a,b=pad("U10",u),pad("L1",l)
        assert a.GetNetCode()==b.GetNetCode()
        path=offset(center,sign*.126)
        tracks(a.GetNet(),p.F_Cu,[a.GetPosition(),*[xy(*q) for q in path],
                   b.GetPosition()],.125)
    # Filter output to the top row of the SoM connector. B.Cu bypasses
    # the populated opposite contact row; two equal standard through-vias.
    center=chamfer([(29.674,46.5),(40.19,46.5),(40.19,39.5)],.4)
    paths=[offset(center,-.126),offset(center,.126)]
    # Equalize the normal-offset inside/outside turn on the shorter P path.
    # The detour is on the broad straight B.Cu section, not a pad escape.
    a=paths[0]
    k=max((i for i,(u,v) in enumerate(zip(a,a[1:])) if abs(u[1]-v[1])<1e-6),
          key=lambda i:abs(a[i+1][0]-a[i][0]))
    x,y=a[k];endx=a[k+1][0]
    e=(length(paths[1])-length(paths[0]))/(2*(math.sqrt(2)-1))
    # Symmetric fanouts at either end have identical length.
    assert .45<e<.65 and endx-x>5
    mid=(x+endx)/2
    paths[0]=[*a[:k+1],(mid-1-e,y),(mid-1,y-e),(mid+1,y-e),
              (mid+1+e,y),*a[k+1:]]
    for i,(l,j) in enumerate((("4","5"),("3","3"))):
        sign=2*i-1
        a,b=pad("L1",l),pad("J2",j)
        assert a.GetNetCode()==b.GetNetCode()
        qa,qb=xy(29.4,46.5+sign*.4),xy(40.19+sign*.4,39.2)
        tracks(a.GetNet(),p.F_Cu,[a.GetPosition(),qa],.125)
        via(a.GetNet(),qa);via(a.GetNet(),qb)
        tracks(a.GetNet(),p.B_Cu,[qa,*[xy(*q) for q in paths[i]],qb],.125)
        tracks(a.GetNet(),p.F_Cu,[qb,xy(40.19+sign*.2,39.4),
               b.GetPosition()],.125)
    g=pad("J2","7").GetNet()
    via(g,xy(29.4,45.3));via(g,xy(40.19,38.2))
    # J2.7 already connects directly to both planes via the existing
    # connector-cavity return. The adjacent external transition return
    # at x40.19/y38.2 is retained; avoid blocking the reset-pin fanout.

    # Provide the series protector's exposed-pad and receiver return paths.
    # Masked copper joins the EP to nearby same-net terminals; conventional
    # vias sit outside all solder lands, not in either exposed-pad stencil.
    g=pad("U10","21").GetNet()
    for num in ("16","17","18","19","20"):
        a=pad("U10",num)
        tracks(g,p.F_Cu,[a.GetPosition(),xy(p.ToMM(a.GetPosition().x)-100,53.0)],.2)
    tracks(g,p.F_Cu,[xy(17.0,53.0),xy(18.6,53.0)],.2)
    tracks(g,p.F_Cu,[pad("U10","18").GetPosition(),pad("U10","21").GetPosition()],.3)
    via(g,xy(17.8,52.6))
    for num in ("6","7","8"):
        a=pad("U10",num)
        tracks(g,p.F_Cu,[a.GetPosition(),xy(p.ToMM(a.GetPosition().x)-100,56.95)],.2)
    tracks(g,p.F_Cu,[xy(17.0,56.95),xy(17.8,56.95)],.2)
    tracks(g,p.F_Cu,[pad("U10","8").GetPosition(),pad("U10","21").GetPosition()],.3)
    tracks(g,p.F_Cu,[pad("U10","13").GetPosition(),pad("U10","21").GetPosition()],.2)
    via(g,xy(17.4,57.3))
    for ref,x,y in (("C45",21.98,52.5),("C46",21.28,58.25),
                    ("C5",23.98,56.15),("C6",24.48,58.25),
                    ("C7",25.27,55.3),("C8",33.2,53.0)):
        gnd_via(ref,"2",x,y,.2)
    # Local bias reservoir, with both vias outside solder lands.
    a,b=pad("U10","3"),pad("C45","1");n=a.GetNet()
    qa,qb=xy(15.6,55.0),xy(21.02,52.5)
    tracks(n,p.F_Cu,[a.GetPosition(),qa],.2);via(n,qa)
    tracks(n,p.B_Cu,[qa,xy(18.52,55.0),qb],.2);via(n,qb)
    tracks(n,p.F_Cu,[qb,b.GetPosition()],.2)
    # Physically duplicate both protected CC contacts at the controller's
    # adjacent sense/switch pads. The isolated VCONN review net stays unpowered.
    route(("U1","10"),("U1","11"),((29.2625,50.738),),width=.18)
    route(("U1","1"),("U1","14"),((26.7375,50.738),),width=.18)
    route(("U1","12"),("U1","13"),width=.18)
    g=pad("U1","15").GetNet()
    for pin in ("8","9"):
        a=pad("U1",pin)
        tracks(g,p.F_Cu,[a.GetPosition(),xy(29.85,p.ToMM(a.GetPosition().y)-100)],.2)
    tracks(g,p.F_Cu,[xy(29.85,52.0),xy(29.85,52.5)],.2)
    tracks(g,p.F_Cu,[pad("U1","9").GetPosition(),pad("U1","15").GetPosition()],.3)
    via(g,xy(30.25,52.25))
    tracks(g,p.F_Cu,[xy(29.85,52.25),xy(30.25,52.25)],.2)
    # Place the 100 nF controller bypass directly beside VDD. The second
    # reservoir and the rest of the module-supplied rail remain to route.
    route(("U1","3"),("U1","4"),((26.7375,53.2625),),width=.18)
    route(("U1","3"),("C7","1"),((26.23,52.5),),width=.18)

    # Protected CC paths, with the shunt capacitor at each actual net.
    # Power and VCONN remain distinct; no role-source path is introduced.
    route(("U10","12"),("C5","1"),width=.15)
    route(("U10","11"),("C6","1"),((21.65,55.8),(22.6,56.75),
          (23.52,56.75)),width=.15)
    a,b=pad("C5","1"),pad("U1","10");n=a.GetNet()
    qa,qb=xy(23.02,56.15),xy(30.25,51.3)
    tracks(n,p.F_Cu,[a.GetPosition(),qa],.15);via(n,qa)
    tracks(n,p.B_Cu,[qa,xy(23.67,56.8),xy(27.5,56.8),xy(29.6,54.7),xy(29.6,51.95),qb],.15)
    via(n,qb);tracks(n,p.F_Cu,[qb,b.GetPosition()],.15)
    a,b=pad("C6","1"),pad("U1","1");n=a.GetNet()
    qa,qb=xy(23.52,58.25),xy(25.9,51.4)
    tracks(n,p.F_Cu,[a.GetPosition(),qa],.15);via(n,qa)
    tracks(n,p.B_Cu,[qa,xy(22.5,57.23),xy(22.5,51.8),xy(25.0,51.8),qb],.15)
    via(n,qb);tracks(n,p.F_Cu,[qb,b.GetPosition()],.15)

    # Sense-only VBUS input protection: local BGA outer-ball escapes and
    # reservoir/sense resistor. The raw VBUS net is NEVER a system rail.
    route(("U5","C2"),("C28","1"),((16.8,47.3),(16.225,47.875)),width=.2)
    route(("U5","A3"),("C29","1"),((17.2,45.25),(19.1,45.25)),width=.2)
    route(("C29","1"),("R31","1"),((20.05,48.713),),width=.25)
    route(("U5","B1"),("C30","1"),((15.45,46.2),(15.45,50.3),(16.45,51.3)),width=.15)
    g=pad("U5","A1").GetNet()
    for a,b in (("A4","B4"),("B4","C4")):
        route(("U5",a),("U5",b),width=.15)
    for pin,x,y in (("A1",15.45,45.5),("B4",18.35,46.2),("C1",16.05,47.2)):
        gnd_via("U5",pin,x,y,.15)
    for ref,x,y in (("C28",18.45,48.6),("C29",21.45,47.0),
                    ("C30",20.35,52.15)):
        gnd_via(ref,"2",x,y,.2)
    # The sense resistor feeds the controller input, not the local supply.
    a,b=pad("R31","2"),pad("U1","2");n=a.GetNet()
    qa,qb=xy(23.463,52.6),xy(25.7,52.15)
    tracks(n,p.F_Cu,[a.GetPosition(),qa],.2);via(n,qa)
    tracks(n,p.B_Cu,[qa,xy(25.25,52.6),qb],.2);via(n,qb)
    tracks(n,p.F_Cu,[qb,b.GetPosition()],.2)

    # Remote VBUS detector, both open drain outputs wired together
    # rather than driving 5 V into the SoM sense pin. Filtered divider
    # inputs, their ground references, and local bypass are distinct.
    route(("R26","1"),("R27","1"),((61.99,23.0),),width=.2)
    route(("R26","1"),("R29","1"),((65.29,22.2),(68.59,22.2)),width=.2)
    route(("R27","2"),("R28","1"),((63.01,25.2),(61.99,26.22)),width=.18)
    route(("R28","1"),("C32","1"),width=.18)
    route(("R28","1"),("U6","3"),((61.99,28.5),(64.45,28.5)),width=.18)
    route(("R29","2"),("R30","1"),((69.61,25.2),(68.59,26.22)),width=.18)
    route(("R30","1"),("C33","1"),width=.18)
    route(("R30","1"),("U6","4"),((68.59,27.95),),width=.18)
    route(("U6","1"),("U6","6"),width=.18)
    route(("U6","5"),("C31","1"),((66.0,27.0),(66.0,29.32)),width=.2)
    route(("U6","2"),("R28","2"),width=.2)
    for ref,x,y in (("R28",62.9,26.2),("R30",69.61,27.75),("R26",66.31,23.8),
                    ("C31",66.28,30.75),("C32",62.98,30.25),("C33",69.58,30.25)):
        gnd_via(ref,"2",x,y,.18)
    # Module-side PCIe low-speed control path. These retain individual
    # series links and preserve the clock and data pairs.
    a,b=pad("J2","9"),pad("R10","1");n=a.GetNet()
    qa,qb=xy(38.15,39.25),xy(48.49,46.8)
    tracks(n,p.F_Cu,[a.GetPosition(),xy(39.19,39.8),xy(38.85,39.8),qa],.15)
    via(n,qa);via(n,qb)
    tracks(n,p.B_Cu,[qa,xy(38.15,37.3),xy(48.49,37.3),qb],.15)
    tracks(n,p.F_Cu,[qb,b.GetPosition()],.15)
    a,b=pad("J2","2"),pad("R11","1");n=a.GetNet()
    qa,qb=xy(41.2,44.4),xy(42.49,49.2)
    tracks(n,p.F_Cu,[a.GetPosition(),xy(40.79,44.0),qa],.15)
    via(n,qa);via(n,qb)
    tracks(n,p.B_Cu,[qa,xy(41.2,47.91),qb],.15)
    tracks(n,p.F_Cu,[qb,b.GetPosition()],.15)
    a,b=pad("J3","37"),pad("R12","1");n=a.GetNet()
    qa,qb=xy(50.0,32.5),xy(45.49,49.2)
    # Local service-layer hop clears the actual module 3.3 V supply
    # fanout without crossing or splitting the 5 V power trunk.
    wa,wb=xy(23.2,14.5),xy(31.6,14.5)
    tracks(n,p.F_Cu,[a.GetPosition(),xy(6.9,22.28),xy(6.9,13.8),
                   xy(7.9,12.8),xy(21.5,12.8),wa],.15)
    via(n,wa);via(n,wb)
    tracks(n,p.B_Cu,[wa,wb],.15)
    tracks(n,p.F_Cu,[wb,xy(33.3,12.8),xy(48.5,12.8),xy(50,14.3),qa],.15)
    via(n,qa);via(n,qb)
    tracks(n,p.B_Cu,[qa,xy(50.0,47.5),xy(48.3,49.2),qb],.15)
    tracks(n,p.F_Cu,[qb,b.GetPosition()],.15)

    # Carry the open-drain detector output back to the exact module input.
    # A local F/B/F/B crossing passes the existing presence/PCIe corridors
    # without carving either reference plane or sharing the sense voltage.
    a,b=pad("J3","98"),pad("U6","1");n=a.GetNet()
    qa,qb,qc,qd=xy(51.5,36.7),xy(56.4,32.7),xy(60.4,29.7),xy(64.0,25.2)
    tracks(n,p.F_Cu,[a.GetPosition(),xy(12.2,34.28),xy(14.62,36.7),qa],.15)
    for q in (qa,qb,qc,qd):via(n,q)
    tracks(n,p.B_Cu,[qa,xy(55.4,36.7),xy(56.4,35.7),qb],.15)
    tracks(n,p.F_Cu,[qb,qc],.15)
    tracks(n,p.B_Cu,[qc,xy(60.4,27.0),xy(62.2,25.2),qd],.15)
    tracks(n,p.F_Cu,[qd,b.GetPosition()],.15)
    # Protected high-impedance sense branch from the CC receiver node to
    # the voltage-window divider. Nothing here provides positive power.
    a,b=pad("U1","2"),pad("R26","1");n=a.GetNet()
    qa,qb=xy(25.7,52.15),xy(61.4,31.0)
    tracks(n,p.B_Cu,[qa,xy(26.7,52.15),xy(29,49.85),xy(59.5,49.85),
                   xy(59.5,38.8),xy(57.5,36.8),xy(57.5,33.0),qb],.18)
    via(n,qb)
    tracks(n,p.F_Cu,[qb,xy(61.4,22.4),xy(64.69,22.4),b.GetPosition()],.18)

    # Module-generated VCC_3V3_S0 only: two real parallel contacts,
    # local GPIO reference strap, and the protected Type-C controller rail.
    # This is NOT the SSD's 3V3_PCIE supply or connector VBUS.
    a,b=pad("J1","84"),pad("J1","86");n=a.GetNet()
    q=xy(24.19,10.2)
    tracks(n,p.F_Cu,[a.GetPosition(),xy(24.39,10.0),q,b.GetPosition()],.15)
    tracks(n,p.F_Cu,[q,xy(24.19,14.0),pad("R1","1").GetPosition()],.25)
    qa,qb=xy(24.19,15.5),xy(23.7,44.3)
    tracks(n,p.F_Cu,[xy(24.19,14.0),qa],.3)
    via(n,qa);via(n,qb)
    tracks(n,p.B_Cu,[qa,xy(24.19,43.81),qb],.35)
    tracks(n,p.F_Cu,[qb,xy(30.7,44.3),xy(31.52,45.12),
                   pad("C8","1").GetPosition()],.3)
    route(("C8","1"),("R7","1"),width=.25)
    tracks(n,p.F_Cu,[pad("R7","1").GetPosition(),xy(31.49,58.7),
                   xy(26.23,58.7),pad("C7","1").GetPosition()],.25)
    route(("C7","1"),("R47","1"),((26.23,56.44),),width=.2)
    # Dedicated short decoupling from the protector VDD pin.
    route(("U10","10"),("C46","1"),((18.6,57.5),),width=.2)
    qa,qb=xy(20.32,58.7),xy(26.23,58.7)
    tracks(n,p.F_Cu,[pad("C46","1").GetPosition(),qa],.25)
    via(n,qa);via(n,qb)
    tracks(n,p.B_Cu,[qa,xy(20.72,59.1),xy(25.83,59.1),qb],.25)

    # Branch to the remote voltage-window comparator, clear of its
    # sense/divider copper. Use the rear side past the right end of the
    # module-presence network, never cross via the ground planes.
    q=xy(65.32,30.8)
    tracks(n,p.B_Cu,[xy(24.19,15.5),xy(25.19,16.5),xy(68.9,16.5),
                    xy(68.9,19.9),xy(70.7,21.7),xy(70.7,31.4),
                    xy(70.1,32.0),xy(66.52,32.0),q],.35)
    via(n,q)
    tracks(n,p.F_Cu,[q,pad("C31","1").GetPosition()],.25)

    # Actual module reference strap output, separate from VCC_3V3_S0
    # on either side of R1. The same reference supplies the user button
    # pull-up and OLED translator's module-side domain.
    route(("J1","78"),("R1","2"),((25.59,11.6),(30.51,11.6)),width=.18)
    a,b=pad("R1","2"),pad("C44","1");n=a.GetNet()
    qa,qb=xy(30.51,15.2),xy(75.3,15.2)
    tracks(n,p.F_Cu,[a.GetPosition(),qa],.25);via(n,qa)
    tracks(n,p.B_Cu,[qa,xy(66.8,15.2),xy(67.3,15.7),xy(69.3,15.7),xy(69.8,15.2),qb],.25);via(n,qb)
    tracks(n,p.F_Cu,[qb,xy(75.9,15.8),xy(83.8,15.8),xy(83.8,27.0),
                   xy(80.75,27.0),xy(80.55,26.8)],.25)
    route(("C44","1"),("U9","7"),((77.52,26.8),(80.55,26.8),
          (80.55,28.75)),width=.2)
    gnd_via("C44","2",78.48,25.2,.2)
    qa,qb=xy(82.6,28.75),xy(84.2,40.3)
    tracks(n,p.F_Cu,[xy(80.55,28.75),qa],.2);via(n,qa)
    tracks(n,p.B_Cu,[qa,xy(84.2,30.35),qb],.25);via(n,qb)
    tracks(n,p.F_Cu,[qb,xy(80.0,44.5),xy(80.0,49.5),xy(78.0,51.5),xy(78.0,56.5),xy(96.5,56.5),
                   xy(96.5,51.0),pad("R34","1").GetPosition()],.2)
    # The local CC IRQ pull-up branch is physically connected, leaving
    # the long SoM path for the next routing step.
    a,b=pad("U1","5"),pad("R7","2");n=a.GetNet()
    qa,qb=xy(30.4,55.2),xy(32.51,57.8)
    tracks(n,p.F_Cu,[a.GetPosition(),xy(27.75,54.6),xy(29.8,54.6),qa],.15)
    via(n,qa);via(n,qb)
    tracks(n,p.B_Cu,[qa,xy(30.4,55.69),qb],.15)
    tracks(n,p.F_Cu,[qb,b.GetPosition()],.15)

    # Close OLED charge-pump and local bypass paths on F.Cu first, then
    # escape the three M.2 sidebands around those compact loops and the
    # audited high-speed corridors. Two inner layers remain GND only.
    local_and_sideband = [
        (('C35', '1'), ('J6', '2'), [
            (0, 84.5, 24.5), (0, 85.7, 25.7), (0, 87.0, 25.7), (0, 87.2, 25.9), (0, 87.2, 26.7),
        ]),
        (('C35', '2'), ('J6', '3'), [
            (0, 85.5, 24.5), (0, 86.4, 25.4), (0, 87.2, 25.4), (0, 87.8, 26.0), (0, 87.8, 26.7),
        ]),
        (('C36', '1'), ('J6', '4'), [
            (0, 86.0, 23.0), (0, 88.2, 25.2), (0, 88.2, 26.7),
        ]),
        (('C36', '2'), ('J6', '5'), [
            (0, 87.0, 23.0), (0, 87.9, 23.9), (0, 87.9, 24.3), (0, 88.0, 24.4), (0, 88.0, 24.5), (0, 88.8, 25.3),
            (0, 88.8, 26.7),
        ]),
        (('C39', '1'), ('J6', '27'), [
            (0, 100.1, 24.0), (0, 99.8, 24.3), (0, 99.8, 26.7),
        ]),
        (('C40', '1'), ('J6', '28'), [
            (0, 100.1, 21.5), (0, 100.2, 21.6), (0, 100.2, 22.5), (0, 100.8, 23.1), (0, 100.8, 24.9), (0, 100.2, 25.5),
            (0, 100.2, 26.7),
        ]),
        (('U7', '5'), ('C37', '1'), [
            (0, 81.6, 22.0), (0, 81.1, 21.5), (0, 81.1, 19.5),
        ]),
        (('U8', '5'), ('C38', '1'), [
            (0, 91.1, 22.0), (0, 92.1, 23.0), (0, 93.6, 23.0),
        ]),
        (('R46', '1'), ('C38', '1'), [
            (0, 91.5, 20.0), (0, 93.6, 22.1), (0, 93.6, 23.0),
        ]),
        (('R39', '1'), ('J6', '26'), [
            (0, 97.5, 23.5), (0, 97.8, 23.8), (0, 97.8, 24.0), (0, 97.7, 24.1), (0, 97.7, 24.4), (0, 97.8, 24.5),
            (0, 97.8, 24.8), (0, 97.7, 24.9), (0, 97.7, 25.1), (0, 97.8, 25.2), (0, 97.8, 25.4), (0, 98.1, 25.7),
            (0, 99.0, 25.7), (0, 99.2, 25.9), (0, 99.2, 26.7),
        ]),
        (('U7', '5'), ('U9', '3'), [
            (0, 81.6, 22.0), (0, 80.3, 23.3), (0, 80.3, 24.4), (0, 80.1, 24.6), (0, 78.4, 24.6), (0, 78.3, 24.7),
            (0, 78.1, 24.7), (0, 77.4, 25.4), (0, 77.1, 25.4), (0, 76.4, 26.1), (0, 76.4, 27.3), (0, 75.8, 27.9),
            (0, 75.8, 29.1), (0, 75.9, 29.2), (0, 76.4, 29.2),
        ]),
        (('U9', '3'), ('C43', '1'), [
            (0, 76.4, 29.2), (0, 75.9, 29.2), (0, 75.2, 28.5), (0, 75.0, 28.5), (0, 74.9, 28.6), (0, 74.1, 28.6),
            (0, 73.5, 28.0),
        ]),
        (('U9', '3'), ('R44', '1'), [
            (0, 76.4, 29.2), (0, 76.3, 29.3), (0, 75.9, 29.3), (0, 74.5, 30.7), (0, 74.5, 33.0),
        ]),
        (('R44', '1'), ('R45', '1'), [
            (0, 74.5, 33.0), (0, 75.1, 32.4), (0, 75.9, 32.4), (0, 76.5, 33.0), (0, 77.5, 33.0),
        ]),
        (('J6', '11'), ('R43', '1'), [
            (0, 91.8, 26.7), (0, 91.8, 27.4), (0, 96.4, 32.0), (0, 97.7, 32.0), (0, 98.0, 32.3), (0, 98.6, 32.3),
            (0, 98.9, 32.0), (0, 105.5, 32.0),
        ]),
        (('U7', '3'), ('R40', '1'), [
            (0, 79.4, 24.0), (0, 78.3, 24.0), (0, 77.4, 24.9), (0, 77.2, 24.9), (0, 77.1, 25.0), (0, 76.9, 25.0),
            (0, 76.8, 24.9), (0, 76.6, 24.9), (0, 76.5, 24.8), (0, 76.5, 24.7), (0, 76.2, 24.4), (0, 76.2, 22.6),
            (0, 76.6, 22.2), (1, 76.6, 22.2), (1, 76.5, 22.1), (1, 76.5, 17.8), (0, 76.5, 17.8), (0, 76.5, 17.0),
        ]),
        (('R41', '1'), ('U9', '6'), [
            (0, 86.0, 21.5), (0, 85.3, 21.5), (0, 84.7, 22.1), (0, 84.7, 23.7), (1, 84.7, 23.7), (1, 83.2, 25.2),
            (1, 83.2, 27.6), (0, 83.2, 27.6), (0, 83.2, 28.9), (0, 83.1, 29.0), (0, 83.1, 29.1), (0, 82.9, 29.3),
            (0, 82.3, 29.3), (0, 82.2, 29.2), (0, 79.6, 29.2),
        ]),
        (('R42', '1'), ('Q2', '1'), [
            (0, 105.5, 26.0), (0, 105.5, 25.2), (0, 105.6, 25.1), (0, 105.6, 24.9), (0, 106.0, 24.5), (0, 106.0, 24.4),
            (0, 106.1, 24.3), (0, 106.1, 23.6), (0, 106.0, 23.5), (0, 106.0, 23.4), (0, 105.9, 23.4), (0, 105.1, 22.6),
            (0, 105.1, 22.0),
        ]),
        (('Q2', '3'), ('R43', '2'), [
            (0, 106.9, 23.0), (0, 106.5, 23.4), (0, 106.5, 24.2), (0, 106.6, 24.3), (0, 106.6, 24.4), (0, 107.0, 24.8),
            (0, 107.0, 25.0), (0, 107.1, 25.1), (0, 107.1, 25.3), (0, 107.0, 25.4), (0, 107.0, 26.5), (0, 106.5, 27.0),
            (0, 106.5, 32.0),
        ]),
        (('R43', '2'), ('J6', '14'), [
            (0, 106.5, 32.0), (0, 105.4, 30.9), (0, 104.6, 30.9), (0, 104.3, 31.2), (0, 104.2, 31.2), (0, 104.1, 31.3),
            (0, 102.2, 31.3), (0, 102.1, 31.2), (0, 102.0, 31.2), (0, 99.7, 28.9), (0, 99.0, 28.9), (0, 98.6, 29.3),
            (0, 98.0, 29.3), (0, 96.3, 27.6), (0, 93.5, 27.6), (0, 93.2, 27.3), (0, 93.2, 26.7),
        ]),
        (('U9', '4'), ('R45', '2'), [
            (0, 76.4, 29.8), (0, 78.5, 31.9), (0, 78.5, 33.0),
        ]),
        (('U9', '5'), ('R44', '2'), [
            (0, 79.6, 29.8), (0, 79.3, 30.1), (0, 79.0, 30.1), (0, 78.4, 30.7), (0, 78.1, 30.7), (1, 78.1, 30.7),
            (1, 76.2, 32.6), (1, 76.2, 33.5), (0, 76.2, 33.5), (0, 75.7, 33.0), (0, 75.5, 33.0),
        ]),
        (('U9', '1'), ('J1', '58'), [
            (0, 76.4, 28.2), (0, 76.6, 28.0), (0, 76.6, 27.9), (0, 76.9, 27.6), (1, 76.9, 27.6), (1, 71.1, 21.8),
            (1, 71.1, 21.4), (1, 69.4, 19.7), (1, 69.4, 18.1), (1, 69.6, 17.9), (0, 69.6, 17.9), (0, 66.1, 14.4),
            (0, 65.7, 14.4), (0, 65.6, 14.5), (0, 65.4, 14.5), (0, 65.3, 14.6), (0, 65.1, 14.6), (0, 65.0, 14.5),
            (0, 64.8, 14.5), (0, 60.1, 9.8), (0, 59.5, 9.8), (0, 59.1, 10.2), (0, 55.9, 10.2), (0, 55.2, 9.5),
            (0, 41.6, 9.5), (0, 41.0, 10.1), (0, 29.7, 10.1), (0, 29.6, 10.0), (0, 29.6, 9.5),
        ]),
        (('U9', '8'), ('J1', '56'), [
            (0, 79.6, 28.2), (0, 77.4, 28.2), (1, 77.4, 28.2), (1, 75.8, 28.2), (1, 75.6, 28.4), (1, 75.4, 28.4),
            (1, 75.3, 28.5), (1, 72.2, 28.5), (0, 72.2, 28.5), (0, 69.9, 30.8), (0, 67.1, 30.8), (0, 66.6, 31.3),
            (0, 65.5, 31.3), (0, 65.4, 31.4), (0, 61.9, 31.4), (0, 61.8, 31.5), (0, 61.6, 31.5), (0, 61.5, 31.6),
            (0, 58.5, 31.6), (0, 58.4, 31.7), (0, 58.3, 31.7), (0, 56.8, 33.2), (0, 56.6, 33.2), (0, 56.5, 33.3),
            (0, 56.3, 33.3), (0, 56.2, 33.2), (0, 56.0, 33.2), (0, 55.6, 32.8), (0, 55.4, 32.8), (0, 55.3, 32.7),
            (0, 55.1, 32.7), (0, 50.3, 27.9), (0, 50.3, 14.1), (0, 46.3, 10.1), (0, 41.8, 10.1), (1, 41.8, 10.1),
            (1, 41.2, 9.5), (1, 31.0, 9.5), (1, 30.1, 8.6), (0, 30.1, 8.6), (0, 30.0, 8.7), (0, 30.0, 9.5),
        ]),
        (('J6', '9'), ('J6', '11'), [
            (0, 90.8, 26.7), (0, 90.8, 27.4), (0, 91.0, 27.6), (0, 91.5, 27.6), (0, 91.8, 27.3), (0, 91.8, 26.7),
        ]),
        (('U7', '5'), ('J6', '9'), [
            (0, 81.6, 22.0), (0, 82.3, 22.0), (0, 82.4, 22.1), (0, 83.2, 22.1), (1, 83.2, 22.1), (1, 84.2, 23.1),
            (1, 84.8, 23.1), (1, 84.9, 23.2), (1, 85.1, 23.2), (1, 85.6, 23.7), (1, 85.6, 23.8), (1, 85.9, 24.1),
            (1, 85.9, 26.3), (0, 85.9, 26.3), (0, 86.3, 26.7), (0, 86.3, 27.4), (0, 86.5, 27.6), (0, 90.5, 27.6),
            (0, 90.8, 27.3), (0, 90.8, 26.7),
        ]),
        (('R44', '2'), ('J6', '18'), [
            (0, 75.5, 33.0), (0, 76.0, 33.0), (0, 76.3, 33.3), (0, 76.8, 33.3), (0, 77.1, 33.6), (0, 78.9, 33.6),
            (0, 82.9, 29.6), (0, 83.1, 29.6), (0, 83.7, 29.0), (0, 83.7, 28.6), (0, 83.8, 28.5), (0, 83.8, 28.3),
            (1, 83.8, 28.3), (1, 83.7, 28.2), (1, 83.1, 28.2), (1, 83.0, 28.1), (1, 82.8, 28.1), (1, 82.7, 28.0),
            (1, 82.7, 27.8), (1, 82.6, 27.7), (1, 82.6, 22.0), (1, 82.7, 21.9), (1, 82.7, 21.7), (1, 82.8, 21.6),
            (1, 83.0, 21.6), (1, 83.1, 21.5), (1, 83.4, 21.5), (1, 85.9, 19.0), (1, 85.9, 18.3), (0, 85.9, 18.3),
            (0, 86.1, 18.5), (0, 88.6, 18.5), (0, 88.7, 18.6), (0, 92.6, 18.6), (0, 92.7, 18.7), (0, 92.9, 18.7),
            (0, 95.2, 21.0), (0, 95.2, 21.1), (0, 96.2, 22.1), (0, 96.2, 23.9), (0, 95.2, 24.9), (0, 95.2, 26.7),
        ]),
        (('R45', '2'), ('J6', '19'), [
            (0, 78.5, 33.0), (0, 78.5, 32.3), (0, 78.6, 32.2), (1, 78.6, 32.2), (1, 78.7, 32.1), (1, 78.7, 28.5),
            (1, 76.9, 26.7), (1, 76.8, 26.7), (1, 75.9, 25.8), (0, 75.9, 25.8), (0, 75.4, 25.8), (0, 73.5, 23.9),
            (0, 73.5, 23.7), (0, 73.4, 23.6), (0, 73.4, 23.4), (0, 73.5, 23.3), (0, 73.5, 23.1), (0, 74.1, 22.5),
            (0, 74.1, 20.4), (0, 75.1, 20.4), (0, 75.9, 19.6), (0, 76.0, 19.6), (0, 76.0, 19.5), (0, 76.1, 19.4),
            (0, 79.5, 19.4), (0, 80.4, 18.5), (0, 83.0, 18.5), (0, 83.2, 18.3), (1, 83.2, 18.3), (1, 84.1, 18.3),
            (1, 84.6, 17.8), (1, 85.3, 17.8), (0, 85.3, 17.8), (0, 85.7, 17.8), (0, 85.8, 17.7), (0, 86.0, 17.7),
            (0, 86.1, 17.8), (0, 86.3, 17.8), (0, 86.7, 18.2), (0, 88.8, 18.2), (0, 88.9, 18.3), (0, 92.8, 18.3),
            (0, 92.9, 18.4), (0, 93.1, 18.4), (0, 95.8, 21.1), (0, 95.8, 21.2), (0, 96.5, 21.9), (0, 96.5, 24.1),
            (0, 95.8, 24.8), (0, 95.8, 26.7),
        ]),
        (('C38', '1'), ('J6', '6'), [
            (0, 93.6, 23.0), (0, 92.9, 23.0), (0, 92.5, 23.4), (0, 90.3, 23.4), (0, 89.8, 23.9), (0, 89.8, 24.4),
            (0, 89.2, 25.0), (0, 89.2, 26.7),
        ]),
        (('R11', '2'), ('J5', '52'), [
            (0, 43.5, 50.0), (0, 47.9, 45.6), (0, 48.0, 45.6), (0, 48.0, 45.5), (0, 48.1, 45.5), (0, 48.1, 45.4),
            (0, 50.9, 42.6), (1, 50.9, 42.6), (1, 50.9, 36.6), (1, 51.0, 36.5), (1, 51.0, 36.3), (1, 55.1, 32.2),
            (1, 55.4, 32.2), (0, 55.4, 32.2), (0, 61.1, 26.5), (0, 61.1, 22.1), (0, 64.8, 22.1), (0, 65.0, 21.9),
            (0, 65.1, 21.9), (0, 65.2, 21.8), (0, 66.3, 21.8), (0, 69.6, 18.5), (0, 69.8, 18.5), (0, 69.9, 18.4),
            (0, 80.0, 18.4), (0, 80.2, 18.2), (0, 82.2, 18.2), (0, 82.5, 17.9), (1, 82.5, 17.9), (1, 82.7, 17.9),
            (1, 82.8, 17.8), (1, 83.0, 17.8), (1, 83.1, 17.7), (1, 84.2, 17.7), (1, 84.4, 17.5), (1, 84.7, 17.5),
            (1, 84.9, 17.3), (1, 85.1, 17.3), (1, 85.2, 17.2), (1, 85.4, 17.2), (1, 86.5, 16.1), (1, 86.6, 16.1),
            (1, 86.7, 16.0), (1, 87.5, 16.0), (1, 87.6, 16.1), (1, 87.7, 16.1), (1, 88.2, 16.6), (1, 90.2, 16.6),
            (1, 90.2, 16.7), (1, 90.3, 16.8), (1, 90.3, 18.7), (1, 90.2, 18.8), (1, 90.2, 18.9), (1, 89.8, 19.3),
            (1, 89.8, 20.2), (1, 90.2, 20.6), (1, 90.2, 20.7), (1, 90.3, 20.8), (1, 90.3, 22.2), (1, 90.2, 22.3),
            (1, 90.2, 22.4), (1, 90.1, 22.5), (1, 89.2, 22.5),
        ]),
        (('R10', '2'), ('J5', '50'), [
            (0, 49.5, 46.0), (0, 49.5, 46.8), (0, 48.9, 47.4), (0, 48.9, 50.0), (0, 48.5, 50.4), (1, 48.5, 50.4),
            (1, 80.0, 50.4), (1, 80.9, 51.3), (1, 81.0, 51.3), (1, 81.1, 51.4), (1, 81.2, 51.4), (1, 81.3, 51.5),
            (1, 81.5, 51.5), (1, 81.6, 51.6), (1, 85.4, 51.6), (1, 85.5, 51.5), (1, 85.7, 51.5), (1, 85.8, 51.4),
            (1, 85.9, 51.4), (1, 86.0, 51.3), (1, 86.1, 51.3), (1, 90.7, 46.7), (1, 99.7, 46.7), (1, 99.8, 46.6),
            (1, 99.9, 46.6), (1, 100.9, 45.6), (1, 100.9, 45.5), (1, 101.0, 45.4), (1, 101.0, 34.8), (1, 105.4, 30.4),
            (1, 105.4, 30.2), (1, 105.5, 30.1), (1, 105.5, 29.9), (1, 105.4, 29.8), (1, 105.4, 29.6), (1, 101.0, 25.2),
            (1, 101.0, 17.6), (1, 100.9, 17.5), (1, 100.9, 17.0), (1, 100.7, 16.8), (1, 99.4, 16.8), (1, 99.3, 16.9),
            (1, 99.2, 16.9), (1, 98.9, 17.2), (1, 98.9, 18.0), (1, 98.8, 18.1), (1, 98.8, 18.3), (1, 96.3, 20.8),
            (1, 95.9, 20.8), (1, 95.2, 21.5), (1, 91.8, 21.5), (1, 90.3, 23.0), (1, 89.2, 23.0),
        ]),
        (('R12', '2'), ('J5', '54'), [
            (0, 46.5, 50.0), (0, 47.2, 50.0), (0, 47.6, 50.4), (1, 47.6, 50.4), (1, 48.1, 50.9), (1, 48.3, 50.9),
            (1, 48.4, 51.0), (1, 80.1, 51.0), (1, 80.7, 51.6), (1, 80.8, 51.6), (1, 80.9, 51.7), (1, 81.0, 51.7),
            (1, 81.1, 51.8), (1, 81.3, 51.8), (1, 81.4, 51.9), (1, 85.6, 51.9), (1, 85.7, 51.8), (1, 85.9, 51.8),
            (1, 86.0, 51.7), (1, 86.1, 51.7), (1, 86.2, 51.6), (1, 86.3, 51.6), (1, 90.9, 47.0), (1, 99.9, 47.0),
            (1, 100.0, 46.9), (1, 100.1, 46.9), (1, 101.2, 45.8), (1, 101.2, 45.7), (1, 101.3, 45.6), (1, 101.3, 35.0),
            (1, 105.7, 30.6), (1, 105.7, 30.4), (1, 105.8, 30.3), (1, 105.8, 29.7), (1, 105.7, 29.6), (1, 105.7, 29.4),
            (1, 101.3, 25.0), (1, 101.3, 17.4), (1, 101.2, 17.3), (1, 101.2, 16.8), (1, 100.9, 16.5), (1, 99.4, 16.5),
            (1, 97.7, 14.8), (1, 94.9, 14.8), (1, 94.6, 14.5), (1, 94.4, 14.5), (1, 94.3, 14.4), (1, 94.1, 14.4),
            (1, 94.0, 14.5), (1, 93.8, 14.5), (1, 92.7, 15.6), (1, 92.7, 16.9), (1, 92.6, 17.0), (1, 92.6, 17.1),
            (1, 90.4, 19.3), (1, 90.4, 19.5), (0, 90.4, 19.5), (0, 89.5, 20.4), (0, 89.3, 20.4), (1, 89.3, 20.4),
            (1, 89.1, 20.6), (1, 88.3, 20.6), (1, 88.2, 20.7), (1, 88.2, 21.8), (1, 88.4, 22.0), (1, 89.2, 22.0),
        ]),
    ]
    for start, end, path in local_and_sideband:
        a, b = pad(*start), pad(*end)
        assert a.GetNetCode() == b.GetNetCode() > 0
        n = a.GetNet()
        layers = (p.F_Cu, p.B_Cu)
        tracks(n, layers[path[0][0]], [a.GetPosition(),xy(*path[0][1:])], .15)
        for (z,x,y), (zz,xx,yy) in zip(path,path[1:]):
            if z == zz:
                tracks(n,layers[z],[xy(x,y),xy(xx,yy)],.15)
            else:
                assert (x,y)==(xx,yy)
                via(n,xy(x,y))
        tracks(n,layers[path[-1][0]],[xy(*path[-1][1:]),b.GetPosition()],.15)

    # Local display circuit ground returns into the two continuous inner
    # planes. All drills are offset from the solder land.
    display_returns = [
        (('C37', '2'), [(82.9, 19.5), (82.9, 20.7)]),
        (('C38', '2'), [(95.4, 23.0), (95.4, 23.4), (94.6, 24.2), (94.6, 24.3), (94.5, 24.4)]),
        (('C39', '2'), [(101.9, 24.0), (101.9, 22.8)]),
        (('C40', '2'), [(101.9, 21.5), (102.9, 21.5)]),
        (('U7', '2'), [(79.4, 23.0), (78.4, 23.0), (78.2, 22.8)]),
        (('U8', '2'), [(88.9, 23.0), (89.3, 23.0), (90.1, 22.2), (90.1, 21.7), (90.3, 21.5), (90.7, 21.5), (90.9, 21.3)]),
        (('U9', '2'), [(76.4, 28.8), (77.1, 28.8), (77.3, 29.0)]),
        (('Q2', '2'), [(105.1, 24.0), (105.1, 24.7)]),
        (('C43', '2'), [(74.5, 28.0), (75.1, 28.0), (75.2, 27.9)]),
        (('R39', '2'), [(98.5, 23.5), (98.5, 22.5), (98.8, 22.2)]),
        (('R40', '2'), [(77.5, 17.0), (77.5, 17.8)]),
        (('R41', '2'), [(87.0, 21.5), (86.8, 21.7), (86.8, 21.8), (86.5, 22.1), (85.6, 22.1), (85.5, 22.2)]),
        (('R42', '2'), [(106.5, 26.0), (106.5, 25.2)]),
        (('R46', '2'), [(92.5, 20.0), (92.5, 19.2)]),
    ]
    for endpoint, path in display_returns:
        a=pad(*endpoint)
        assert a.GetNetname()=="/GND"
        points=[a.GetPosition(),*[xy(*q) for q in path]]
        tracks(a.GetNet(),p.F_Cu,points,.2)
        via(a.GetNet(),points[-1])

    # FPC return bank: joined adjacent grounds and three short off-pad
    # standard vias. Reserve these exits jointly with VDD/I2C to keep all
    # panel lands accessible without a fine-drill process.
    n=pad("J6","8").GetNet()
    tracks(n,p.F_Cu,[pad("J6","8").GetPosition(),xy(90.25,25.45),xy(91.25,25.45),pad("J6","10").GetPosition()],.15)
    tracks(n,p.F_Cu,[xy(90.7,25.45),xy(90.7,24.95)],.15);via(n,xy(90.7,24.95))
    tracks(n,p.F_Cu,[pad("J6","12").GetPosition(),pad("J6","13").GetPosition(),xy(92.75,25.45),xy(92.55,25.05)],.15)
    via(n,xy(92.55,25.05))
    tracks(n,p.F_Cu,[pad("J6",x).GetPosition() for x in ("15","16","17")],.15)
    tracks(n,p.F_Cu,[pad("J6","16").GetPosition(),xy(94.25,25.25)],.15);via(n,xy(94.25,25.25))

    # Actual low-speed module control links, local fault chain, UI and BOM strap.
    # Native paths are explicitly replayed; the two signal reference planes
    # remain intact and the saved-copper audits are required after regeneration.
    module_controls = [
        (('U1', '7'), ('J1', '36'), [
            (0, 28.8, 53.2), (0, 29.1, 52.9), (0, 29.7, 52.9), (0, 29.8, 52.8), (0, 30.5, 52.8), (0, 30.6, 52.7),
            (0, 30.7, 52.7), (0, 30.7, 52.6), (0, 30.8, 52.5), (0, 30.8, 45.3), (1, 30.8, 45.3), (1, 30.8, 41.1),
            (1, 25.5, 35.8), (1, 25.5, 17.7), (1, 24.8, 17.0), (0, 24.8, 17.0), (0, 23.7, 15.9), (0, 23.7, 15.7),
            (0, 23.6, 15.6), (0, 23.6, 15.4), (0, 23.7, 15.3), (0, 23.7, 15.1), (0, 23.8, 15.0), (0, 23.8, 12.9),
            (0, 20.8, 9.9), (0, 20.8, 9.1), (0, 20.9, 9.0), (0, 20.9, 8.9), (0, 21.0, 8.8), (0, 21.0, 7.8),
            (0, 21.1, 7.7), (0, 21.1, 7.6), (0, 21.3, 7.4), (0, 26.0, 7.4), (1, 26.0, 7.4), (1, 31.2, 7.4),
            (1, 32.2, 8.4), (1, 32.3, 8.4), (1, 32.4, 8.5), (1, 33.0, 8.5), (1, 33.1, 8.6), (1, 33.2, 8.6),
            (0, 33.2, 8.6), (0, 33.5, 8.9), (0, 33.9, 8.9), (0, 33.9, 9.4),
        ]),
        (('U1', '6'), ('J1', '35'), [
            (0, 28.3, 53.4), (0, 28.3, 53.7), (0, 28.4, 53.8), (0, 29.1, 53.8), (0, 29.5, 53.4), (0, 30.2, 53.4),
            (1, 30.2, 53.4), (1, 30.2, 53.2), (1, 30.7, 52.7), (1, 30.7, 52.6), (1, 30.8, 52.5), (1, 30.8, 51.0),
            (1, 30.2, 50.4), (0, 30.2, 50.4), (0, 30.2, 49.7), (0, 27.8, 47.3), (0, 27.8, 46.3), (0, 26.4, 44.9),
            (0, 23.6, 44.9), (0, 23.5, 44.8), (0, 23.3, 44.8), (0, 22.6, 44.1), (0, 20.9, 44.1), (0, 20.9, 44.0),
            (0, 20.8, 43.9), (0, 20.8, 39.9), (0, 23.4, 37.3), (1, 23.4, 37.3), (1, 23.4, 15.6), (1, 22.7, 14.9),
            (1, 22.7, 14.7), (1, 22.6, 14.6), (1, 22.6, 12.2), (1, 22.1, 11.7), (1, 22.1, 11.6), (1, 22.0, 11.5),
            (1, 22.0, 11.4), (1, 21.9, 11.3), (1, 21.9, 10.8), (1, 21.8, 10.7), (1, 21.8, 9.0), (1, 21.1, 8.3),
            (1, 21.1, 8.2), (1, 21.0, 8.1), (1, 21.0, 7.8), (1, 21.1, 7.7), (1, 21.1, 7.6), (1, 21.6, 7.1),
            (1, 21.6, 5.6), (0, 21.6, 5.6), (0, 22.9, 4.3), (0, 22.9, 3.7), (0, 23.0, 3.6), (0, 23.0, 3.4),
            (0, 23.2, 3.2), (0, 30.8, 3.2), (0, 33.4, 5.8), (0, 33.9, 5.8), (0, 33.9, 6.3),
        ]),
        (('R7', '2'), ('J3', '35'), [
            (0, 32.5, 56.9), (0, 32.5, 54.0), (0, 32.0, 53.5), (0, 32.0, 49.5), (0, 32.2, 49.3), (1, 32.2, 49.3),
            (1, 30.4, 47.5), (1, 29.3, 47.5), (1, 29.2, 47.4), (1, 29.0, 47.4), (1, 27.1, 45.5), (1, 26.0, 45.5),
            (0, 26.0, 45.5), (0, 25.7, 45.2), (0, 23.4, 45.2), (0, 23.3, 45.1), (0, 23.1, 45.1), (0, 22.4, 44.4),
            (0, 20.7, 44.4), (0, 14.9, 38.6), (0, 14.1, 38.6), (0, 14.0, 38.5), (0, 14.0, 37.5), (0, 11.5, 35.0),
            (0, 10.5, 35.0), (0, 10.4, 34.9), (0, 10.4, 24.4), (0, 8.5, 22.5), (0, 8.5, 22.0), (0, 8.4, 21.9),
            (0, 8.0, 21.9),
        ]),
        (('R48', '2'), ('J1', '46'), [
            (0, 35.5, 54.9), (0, 35.5, 44.4), (1, 35.5, 44.4), (1, 35.5, 42.2), (1, 35.4, 42.1), (1, 35.4, 32.2),
            (0, 35.4, 32.2), (0, 35.4, 28.5), (0, 24.3, 17.4), (0, 24.3, 17.3), (0, 22.8, 15.8), (1, 22.8, 15.8),
            (1, 22.8, 15.5), (1, 22.4, 15.1), (1, 22.4, 14.9), (1, 22.3, 14.8), (1, 22.3, 12.4), (1, 21.8, 11.9),
            (1, 21.8, 11.8), (1, 21.7, 11.7), (1, 21.7, 11.6), (1, 21.6, 11.5), (1, 21.6, 11.0), (1, 21.5, 10.9),
            (1, 21.5, 9.2), (1, 20.8, 8.5), (1, 20.8, 8.4), (1, 20.7, 8.3), (1, 20.7, 7.6), (1, 20.8, 7.5),
            (1, 20.8, 7.4), (1, 21.0, 7.2), (1, 21.0, 5.5), (1, 21.1, 5.4), (1, 21.1, 5.2), (1, 21.8, 4.5),
            (1, 21.8, 3.7), (1, 21.9, 3.6), (1, 21.9, 3.2), (1, 22.0, 3.1), (1, 22.0, 3.0), (1, 22.1, 2.9),
            (1, 22.1, 2.8), (1, 22.3, 2.6), (1, 22.3, 2.5), (1, 22.4, 2.5), (1, 22.6, 2.3), (1, 22.7, 2.3),
            (1, 22.8, 2.2), (1, 22.9, 2.2), (1, 23.0, 2.1), (1, 24.6, 2.1), (1, 29.6, 7.1), (1, 31.4, 7.1),
            (1, 31.5, 7.2), (1, 31.8, 7.2), (0, 31.8, 7.2), (0, 31.8, 8.8), (0, 31.9, 8.9), (0, 31.9, 9.4),
        ]),
        (('R40', '1'), ('J1', '24'), [
            (0, 76.4, 17.0), (0, 73.0, 17.0), (0, 69.1, 13.1), (0, 69.1, 12.7), (0, 68.8, 12.7), (0, 65.6, 9.5),
            (0, 65.4, 9.5), (0, 65.3, 9.4), (0, 60.5, 9.4), (1, 60.5, 9.4), (1, 59.9, 9.4), (1, 59.1, 10.2),
            (1, 42.8, 10.2), (1, 42.2, 9.6), (1, 42.0, 9.6), (1, 41.9, 9.5), (1, 41.7, 9.5), (1, 41.4, 9.2),
            (1, 36.7, 9.2), (1, 36.1, 8.6), (0, 36.1, 8.6), (0, 36.1, 8.7), (0, 36.3, 8.9), (0, 36.3, 9.4),
        ]),
        (('R42', '1'), ('J1', '31'), [
            (0, 105.4, 26.0), (0, 103.5, 24.1), (0, 103.5, 21.4), (0, 103.4, 21.3), (0, 103.4, 21.1), (0, 103.3, 21.0),
            (0, 103.1, 21.0), (0, 102.6, 20.5), (0, 98.2, 20.5), (0, 92.6, 14.9), (0, 92.5, 14.9), (0, 92.4, 14.8),
            (0, 88.8, 14.8), (0, 87.1, 13.1), (0, 87.1, 12.7), (0, 84.4, 12.7), (0, 77.7, 6.0), (0, 77.5, 6.0),
            (0, 74.7, 3.2), (0, 72.7, 3.2), (0, 71.9, 2.4), (0, 38.8, 2.4), (0, 35.4, 5.8), (0, 34.9, 5.8),
            (0, 34.9, 5.9), (0, 34.8, 6.0), (0, 34.8, 6.3),
        ]),
        (('U10', '9'), ('R47', '2'), [
            (0, 18.3, 56.5), (0, 18.3, 57.8), (0, 18.6, 57.8), (0, 20.0, 59.2), (0, 24.8, 59.2), (0, 25.5, 58.5),
            (1, 25.5, 58.5), (1, 25.6, 58.5), (1, 25.9, 58.2), (1, 26.7, 58.2), (1, 26.8, 58.1), (0, 26.8, 58.1),
            (0, 26.9, 58.1), (0, 27.1, 58.3), (0, 27.9, 58.3), (0, 28.4, 57.8),
        ]),
        (('R47', '2'), ('R48', '1'), [
            (0, 28.6, 57.7), (0, 28.8, 57.7), (0, 31.0, 55.5), (0, 31.0, 54.7), (0, 30.9, 54.6), (1, 30.9, 54.6),
            (1, 33.8, 54.6), (0, 33.8, 54.6), (0, 34.1, 54.6), (0, 34.4, 54.9),
        ]),
        (('R2', '1'), ('J3', '53'), [
            (0, 13.4, 37.9), (0, 10.8, 35.3), (0, 10.3, 35.3), (0, 10.1, 35.1), (0, 10.1, 27.7), (0, 8.5, 26.1),
            (0, 8.5, 25.6), (0, 8.4, 25.5), (0, 8.0, 25.5),
        ]),
        (('J1', '21'), ('R37', '1'), [
            (0, 36.8, 6.3), (0, 36.8, 6.0), (0, 36.9, 5.9), (0, 36.9, 5.8), (0, 64.5, 5.8), (0, 65.4, 4.9),
            (1, 65.4, 4.9), (1, 66.8, 3.5), (1, 67.0, 3.5), (1, 67.1, 3.4), (1, 72.2, 3.4), (1, 72.4, 3.2),
            (1, 73.1, 3.2), (1, 73.5, 2.8), (1, 73.6, 2.8), (1, 73.8, 2.6), (1, 80.1, 2.6), (1, 80.2, 2.7),
            (1, 80.3, 2.7), (1, 85.1, 7.5), (1, 86.0, 7.5), (1, 89.4, 10.9), (1, 90.2, 10.9), (1, 90.4, 11.1),
            (1, 90.5, 11.1), (1, 90.9, 11.5), (1, 91.6, 11.5), (1, 94.2, 14.1), (1, 94.5, 14.1), (1, 94.6, 14.2),
            (1, 94.8, 14.2), (1, 95.1, 14.5), (1, 97.9, 14.5), (1, 99.6, 16.2), (1, 101.1, 16.2), (1, 101.5, 16.6),
            (1, 101.5, 17.1), (1, 101.6, 17.2), (1, 101.6, 19.3), (1, 103.4, 21.1), (1, 103.4, 21.3), (1, 103.5, 21.4),
            (1, 103.5, 22.2), (1, 105.6, 24.3), (1, 105.6, 24.5), (1, 105.7, 24.6), (1, 105.7, 28.9), (1, 106.0, 29.2),
            (1, 106.0, 29.4), (1, 106.1, 29.5), (1, 106.1, 30.5), (1, 106.0, 30.6), (1, 106.0, 30.8), (1, 104.5, 32.3),
            (1, 104.5, 32.6), (0, 104.5, 32.6), (0, 103.9, 32.6), (0, 97.1, 39.4), (0, 96.7, 39.4), (0, 96.4, 39.7),
            (0, 95.0, 39.7), (0, 95.0, 40.7), (0, 90.8, 44.9), (0, 90.8, 45.7), (0, 89.4, 47.1), (0, 89.4, 50.1),
            (0, 86.4, 50.1), (0, 85.6, 50.9),
        ]),
        (('J1', '28'), ('R38', '1'), [
            (0, 35.6, 9.4), (0, 35.6, 8.8), (0, 35.5, 8.7), (0, 35.5, 8.5), (0, 35.6, 8.4), (0, 35.6, 8.2),
            (0, 35.8, 8.0), (0, 35.8, 7.9), (1, 35.8, 7.9), (1, 36.3, 7.4), (1, 55.3, 7.4), (1, 55.9, 6.8),
            (1, 62.6, 6.8), (1, 65.0, 4.4), (1, 65.2, 4.4), (1, 65.3, 4.3), (1, 65.5, 4.3), (1, 66.6, 3.2),
            (1, 66.8, 3.2), (1, 66.9, 3.1), (1, 72.0, 3.1), (1, 72.2, 2.9), (1, 72.9, 2.9), (1, 73.3, 2.5),
            (1, 73.4, 2.5), (1, 73.6, 2.3), (1, 80.3, 2.3), (1, 80.4, 2.4), (1, 80.5, 2.4), (1, 85.3, 7.2),
            (1, 86.2, 7.2), (1, 89.6, 10.6), (1, 90.4, 10.6), (1, 90.6, 10.8), (1, 90.7, 10.8), (1, 91.1, 11.2),
            (1, 91.8, 11.2), (1, 94.4, 13.8), (1, 94.7, 13.8), (1, 94.8, 13.9), (1, 95.0, 13.9), (1, 95.3, 14.2),
            (1, 98.1, 14.2), (1, 99.8, 15.9), (1, 101.3, 15.9), (1, 101.8, 16.4), (1, 101.8, 16.9), (1, 101.9, 17.0),
            (1, 101.9, 19.1), (1, 103.7, 20.9), (1, 103.7, 21.1), (1, 103.8, 21.2), (1, 103.8, 21.6), (1, 107.0, 24.8),
            (1, 107.0, 25.0), (1, 107.1, 25.1), (1, 107.1, 32.5), (1, 101.9, 37.7), (0, 101.9, 37.7), (0, 100.7, 38.9),
            (0, 100.7, 41.8), (0, 100.0, 42.5), (0, 100.0, 45.9), (0, 99.9, 46.0), (0, 99.9, 46.1), (0, 99.7, 46.3),
            (0, 96.5, 46.3), (0, 93.3, 49.5), (0, 93.1, 49.5), (0, 93.0, 49.6), (0, 92.9, 49.6), (0, 91.6, 50.9),
        ]),
        (('J1', '30'), ('R35', '1'), [
            (0, 35.2, 9.4), (0, 35.2, 7.8), (0, 35.3, 7.7), (0, 35.3, 7.5), (0, 35.5, 7.3), (0, 35.5, 7.2),
            (1, 35.5, 7.2), (1, 36.0, 7.2), (1, 36.1, 7.1), (1, 55.1, 7.1), (1, 55.7, 6.5), (1, 62.4, 6.5),
            (1, 64.8, 4.1), (1, 65.0, 4.1), (1, 65.1, 4.0), (1, 65.3, 4.0), (1, 66.4, 2.9), (1, 66.6, 2.9),
            (1, 66.7, 2.8), (1, 71.8, 2.8), (1, 72.0, 2.6), (1, 72.7, 2.6), (1, 73.1, 2.2), (1, 73.2, 2.2),
            (1, 73.4, 2.0), (1, 80.5, 2.0), (1, 80.6, 2.1), (1, 80.7, 2.1), (1, 85.5, 6.9), (1, 86.4, 6.9),
            (1, 88.3, 8.8), (1, 89.6, 8.8), (1, 89.7, 8.9), (1, 89.9, 8.9), (1, 91.9, 10.9), (1, 92.0, 10.9),
            (1, 94.6, 13.5), (1, 94.9, 13.5), (1, 95.0, 13.6), (1, 95.5, 13.6), (0, 95.5, 13.6), (0, 97.9, 16.0),
            (0, 98.4, 16.0), (0, 98.5, 16.1), (0, 98.7, 16.1), (0, 103.3, 20.7), (0, 103.5, 20.7), (0, 104.3, 21.5),
            (0, 106.0, 21.5), (0, 107.0, 22.5), (0, 107.9, 22.5), (0, 107.9, 43.1), (0, 102.4, 48.6), (0, 102.4, 49.0),
            (0, 99.9, 51.5), (0, 99.9, 52.6), (0, 98.6, 53.9),
        ]),
        (('J3', '100'), ('J3', '99'), [
            (0, 11.1, 34.7), (0, 12.1, 34.7), (0, 14.4, 37.0), (0, 14.7, 37.0), (0, 15.0, 37.3), (1, 15.0, 37.3),
            (1, 14.7, 37.6), (1, 14.7, 39.2), (0, 14.7, 39.2), (0, 12.4, 39.2), (0, 8.0, 34.8),
        ]),
    ]
    # Internal rear service row at the top edge, outside the SSD bay.
    module_controls.extend([
        (('J1', '55'), ('TP4', '1'), [
            (0, 30.0, 6.3), (0, 30.0, 6.0), (0, 30.1, 5.9), (0, 30.1, 5.8), (0, 30.7, 5.8), (0, 31.6, 4.9),
            (1, 31.6, 4.9), (1, 34.9, 1.6),
        ]),
        (('J1', '51'), ('TP5', '1'), [
            (0, 30.8, 6.5), (0, 30.8, 6.8), (0, 30.9, 6.9), (0, 30.9, 7.0), (0, 31.2, 7.3), (0, 31.2, 8.4),
            (1, 31.2, 8.4), (1, 31.7, 8.4), (1, 32.0, 8.7), (1, 32.1, 8.7), (1, 32.2, 8.8), (1, 32.5, 8.8),
            (1, 32.8, 9.1), (1, 33.0, 9.1), (1, 33.1, 9.2), (1, 33.3, 9.2), (1, 33.4, 9.1), (1, 33.5, 9.1),
            (1, 33.7, 8.9), (1, 33.7, 6.8), (1, 38.9, 1.6),
        ]),
        (('J1', '99'), ('TP8', '1'), [
            (0, 21.1, 6.4), (0, 20.9, 6.4), (0, 17.1, 2.6), (1, 17.1, 2.6), (1, 16.1, 1.6),
        ]),
        (('J1', '93'), ('TP6', '1'), [
            (0, 22.3, 6.5), (0, 22.3, 6.9), (0, 22.2, 7.0), (0, 20.9, 7.0), (0, 20.6, 6.7), (0, 20.4, 6.7),
            (1, 20.4, 6.7), (1, 20.4, 1.9), (1, 20.1, 1.6),
        ]),
    ])
    for start, end, path in module_controls:
        a,b=pad(*start),pad(*end)
        assert a.GetNetCode()==b.GetNetCode()>0
        n=a.GetNet()
        layers=(p.F_Cu,p.B_Cu)
        tracks(n,layers[path[0][0]],[a.GetPosition(),xy(*path[0][1:])],.15)
        for (z,x,y),(zz,xx,yy) in zip(path,path[1:]):
            if z==zz:
                tracks(n,layers[z],[xy(x,y),xy(xx,yy)],.15)
            else:
                assert (x,y)==(xx,yy)
                via(n,xy(x,y))
        tracks(n,layers[path[-1][0]],[xy(*path[-1][1:]),b.GetPosition()],.15)

    # Connect the remaining module ground lands and service-return land
    # to the two inner planes with off-pad standard vias. No isolated
    # carrier ground contact is left merely assigned in the schematic.
    remaining_ground = [
        (('J2', '31'), [
            (0, 34.8, 40.3), (0, 34.8, 39.6),
        ]),
        (('J2', '32'), [
            (0, 34.8, 43.4), (0, 34.8, 42.7),
        ]),
        (('J2', '37'), [
            (0, 33.6, 40.3), (0, 33.6, 39.6),
        ]),
        (('J2', '38'), [
            (0, 33.6, 43.4), (0, 33.6, 42.7),
        ]),
        (('J2', '44'), [
            (0, 32.4, 43.4), (0, 32.4, 42.7),
        ]),
        (('J2', '50'), [
            (0, 31.2, 43.4), (0, 31.2, 42.9), (0, 31.4, 42.7),
        ]),
        (('J2', '55'), [
            (0, 30.0, 40.6), (0, 30.0, 41.3),
        ]),
        (('J2', '56'), [
            (0, 30.0, 43.4), (0, 30.0, 42.7),
        ]),
        (('J2', '61'), [
            (0, 28.8, 40.6), (0, 28.8, 41.3),
        ]),
        (('J2', '62'), [
            (0, 28.8, 43.4), (0, 28.8, 42.7),
        ]),
        (('J2', '67'), [
            (0, 27.6, 40.3), (0, 27.6, 39.6),
        ]),
        (('J2', '68'), [
            (0, 27.6, 43.4), (0, 27.6, 42.7),
        ]),
        (('J2', '73'), [
            (0, 26.4, 40.3), (0, 26.4, 39.6),
        ]),
        (('J2', '74'), [
            (0, 26.4, 43.4), (0, 26.4, 42.7),
        ]),
        (('J2', '79'), [
            (0, 25.2, 40.3), (0, 25.2, 39.6),
        ]),
        (('J2', '80'), [
            (0, 25.2, 43.4), (0, 25.2, 42.7),
        ]),
        (('J2', '85'), [
            (0, 24.0, 40.3), (0, 24.0, 40.0), (0, 23.9, 39.9), (0, 23.8, 39.9), (0, 23.5, 39.6),
        ]),
        (('J2', '86'), [
            (0, 23.9, 43.4), (0, 23.9, 43.0), (0, 23.8, 42.9), (0, 23.7, 42.9), (0, 23.5, 42.7),
        ]),
        (('J2', '91'), [
            (0, 22.8, 40.6), (0, 22.8, 40.9), (0, 22.9, 41.0), (0, 23.1, 41.0), (0, 23.4, 41.3),
        ]),
        (('J2', '92'), [
            (0, 22.7, 43.4), (0, 22.7, 43.0), (0, 22.6, 42.9), (0, 21.8, 42.9), (0, 21.6, 42.7),
        ]),
        (('J2', '97'), [
            (0, 21.6, 40.6), (0, 21.6, 41.3),
        ]),
        (('J2', '98'), [
            (0, 21.5, 43.4), (0, 21.5, 42.0),
        ]),
        (('J3', '1'), [
            (0, 7.9, 15.0), (0, 7.9, 14.5),
        ]),
        (('J3', '2'), [
            (0, 11.0, 15.0), (0, 11.0, 14.5),
        ]),
        (('J3', '21'), [
            (0, 8.0, 19.1), (0, 8.5, 19.1), (0, 8.7, 18.9),
        ]),
        (('J3', '31'), [
            (0, 8.0, 21.1), (0, 8.5, 21.1), (0, 8.7, 20.9),
        ]),
        (('J3', '38'), [
            (0, 10.9, 22.3), (0, 10.2, 22.3),
        ]),
        (('J3', '41'), [
            (0, 7.8, 23.1), (0, 7.1, 23.1),
        ]),
        (('J3', '44'), [
            (0, 10.9, 23.4), (0, 10.2, 23.4),
        ]),
        (('J3', '47'), [
            (0, 7.8, 24.3), (0, 7.1, 24.3),
        ]),
        (('J3', '50'), [
            (0, 11.1, 24.6), (0, 12.5, 24.6), (0, 12.6, 24.5),
        ]),
        (('J3', '55'), [
            (0, 7.8, 25.9), (0, 7.1, 25.9),
        ]),
        (('J3', '56'), [
            (0, 11.1, 25.9), (0, 12.7, 25.9),
        ]),
        (('J3', '61'), [
            (0, 7.8, 27.1), (0, 7.1, 27.1),
        ]),
        (('J3', '62'), [
            (0, 11.1, 27.1), (0, 12.7, 27.1),
        ]),
        (('J3', '67'), [
            (0, 7.8, 28.3), (0, 7.1, 28.3),
        ]),
        (('J3', '68'), [
            (0, 11.1, 28.3), (0, 12.7, 28.3),
        ]),
        (('J3', '71'), [
            (0, 7.8, 29.1), (0, 7.1, 29.1),
        ]),
        (('J3', '74'), [
            (0, 11.1, 29.4), (0, 12.5, 29.4), (0, 12.7, 29.2),
        ]),
        (('J3', '75'), [
            (0, 7.8, 29.9), (0, 7.1, 29.9),
        ]),
        (('J3', '99'), [
            (0, 7.9, 34.8), (0, 7.9, 35.3),
        ]),
        (('R2', '2'), [
            (0, 14.6, 38.0), (0, 15.3, 38.0),
        ]),
        (('TP3', '1'), [
            (1, 45.4, 1.5),
        ]),
    ]
    for endpoint,path in remaining_ground:
        a=pad(*endpoint)
        assert a.GetNetname()=="/GND" and len({z for z,*_ in path})==1
        n=a.GetNet()
        layer=(p.F_Cu,p.B_Cu)[path[0][0]]
        pts=[a.GetPosition(),*[xy(x,y) for _,x,y in path]]
        tracks(n,layer,pts,.20 if endpoint==("TP3","1") else .15)
        via(n,pts[-1])

    # Plane reservations are full inside the edge clearance, rather than
    # fragmenting the high-speed return paths with an arbitrary power split.
    # Final board must still pass return-path, current/thermal and DFM checks.
    for layer in (p.In1_Cu,p.In2_Cu):
        z=p.ZONE(board);z.SetLayer(layer);z.SetNet(pad("D7","1").GetNet())
        z.SetLocalClearance(p.FromMM(.2));z.SetMinThickness(p.FromMM(.2))
        z.SetPadConnection(p.ZONE_CONNECTION_FULL)
        outline=z.Outline();outline.NewOutline()
        for x,y in ((.5,.5),(109.5,.5),(109.5,59.5),(.5,59.5)):
            outline.Append(p.FromMM(100+x),p.FromMM(100+y))
        board.Add(z)
    p.ZONE_FILLER(board).Fill(board.Zones())
