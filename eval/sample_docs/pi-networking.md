# Pi Networking Notes

The Pi uses a fixed address on the home network so other devices can always find it. The address is reserved so it does not collide with devices handed out by the router.

Services listen on localhost unless they truly need to be reached from another machine. Binding to every interface is avoided because anything on the network could then talk to the service.

Remote access goes through SSH with key-based login. Password login is turned off. If the network ever goes down after a change, undo the last setting first and test again.
