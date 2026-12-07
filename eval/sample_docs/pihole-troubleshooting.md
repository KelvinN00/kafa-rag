# Pi-hole Troubleshooting

If a website breaks after blocking was tightened, open the query log and look for the blocked domain around the time of the failure. Add it to the allowlist and the page usually works again.

If every site fails to load, check that the DNS service is running and that the router or device is still pointing at it. Restarting the DNS service fixes most stalls.

Apps that retry a blocked request many times in a row can fill the log with identical entries. That pattern is a retry storm, and it is a good sign the domain belongs on the allowlist.

Keep a fallback DNS server configured on at least one device so a Pi outage never leaves the household offline.
