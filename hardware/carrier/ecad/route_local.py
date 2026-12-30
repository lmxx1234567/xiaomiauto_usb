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

    def via(net, point):
        v=p.PCB_VIA(board);v.SetPosition(point);v.SetWidth(p.FromMM(.6))
        v.SetDrill(p.FromMM(.3));v.SetViaType(p.VIATYPE_THROUGH)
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
