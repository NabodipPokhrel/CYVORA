"""Curated first-response information and fictional awareness scenarios.
Official source URLs checked 2026-12-26. No external API calls or redirects.
"""
CHECKED_ON="26 December 2026"
LINKS={
    "police": ("Nepal Police Cyber Bureau — report cybercrime","https://cyberbureau.nepalpolice.gov.np/report-cyber-crime/"),
    "police_contact": ("Cyber Bureau — contact & follow-up","https://cyberbureau.nepalpolice.gov.np/about-us/contact-us/"),
    "nrb": ("Nepal Rastra Bank — grievance portal","https://gunaso.nrb.org.np/"),
    "meta": ("Meta — account compromise guidance","https://www.meta.com/help/policies/539039418231124/"),
    "facebook": ("Facebook — hacked account recovery","https://www.facebook.com/hacked"),
    "instagram": ("Instagram — hacked account recovery","https://www.instagram.com/hacked/"),
    "google": ("Google — secure a compromised account","https://support.google.com/accounts/answer/6294825?hl=en"),
    "esewa": ("eSewa — official support contacts","https://blog.esewa.com.np/contact-us"),
    "esewa_fraud": ("eSewa — disputes, fraud and misuse","https://blog.esewa.com.np/report-fraud-and-misuse"),
    "khalti": ("Khalti — official support contacts","https://khalti.com/contact/"),
    "ntc": ("Nepal Telecom — customer care","https://www.ntc.net.np/post/contact-info"),
    "ncell": ("Ncell — customer care and SIM services","https://www.ncell.com.np/en/individual/contact-us"),
}
GUIDES={
 "facebook": {
  "title":"Hacked Facebook account","group":"Account recovery","icon":"FB",
  "summary":"Lost access, unfamiliar messages or a changed password.",
  "urgent":"Use a device you know is safe; warn friends not to respond to requests from the compromised account.",
  "steps":[
   "Navigate directly to Facebook's official recovery page, preferably from a device previously used to sign in.",
   "Secure the email account associated with Facebook. Follow the platform's verified recovery prompts.",
   "If you regain access, change to a unique password, review recent sessions and remove unknown devices or apps.",
   "Enable two-step verification and review recovery details, ads or payment methods. Preserve evidence of suspicious activity.",
   "Report impersonation or fraud to the platform and, if appropriate, Nepal Police Cyber Bureau. Do not hire unofficial recovery agents."
  ],"links":["facebook","meta","police"]},
 "instagram": {
  "title":"Hacked Instagram account","group":"Account recovery","icon":"IG",
  "summary":"Strange posts, changed profile details or a login you did not make.",
  "urgent":"Access recovery directly through Instagram, not through a message offering to recover your account.",
  "steps":[
   "Open Instagram's hacked-account recovery page from a trusted device and follow the official prompts.",
   "Review and secure the linked email account. Do not share login links, verification codes or passwords.",
   "When access is restored, reset the password, review logged-in devices and sign out of unknown sessions.",
   "Enable two-step verification and check connected applications. Warn contacts about messages sent from the account.",
   "Keep screenshots of unauthorized posts or messages; report to the platform and Cyber Bureau where relevant."
  ],"links":["instagram","meta","police"]},
 "email": {
  "title":"Compromised email account","group":"Account recovery","icon":"@",
  "summary":"Suspicious sent mail, forwarding rules or sign-ins.",
  "urgent":"Email may reset other accounts. Secure it from a trusted device before securing connected services.",
  "steps":[
   "Use the email provider's official account recovery flow. For Google or Gmail, open the Google Account Help guide below.",
   "Change your password to a new, unique one if access is available; review recent security events and remove unfamiliar devices.",
   "Inspect recovery email and phone settings, forwarding rules, filters and connected applications. Reverse changes you did not make.",
   "Set up stronger authentication and update passwords on other accounts that shared the compromised password.",
   "Tell affected contacts to ignore unusual messages. Preserve relevant evidence, and report financial or other suspected cybercrime separately."
  ],"links":["google","police"]},
 "bank": {
  "title":"Suspicious banking transaction","group":"Money & payment","icon":"₨",
  "summary":"Unknown transfer, card payment or mobile-banking request.",
  "urgent":"Contact your bank immediately through the number in its official app, card or website. Ask its fraud team to restrict affected services.",
  "steps":[
   "Stop interacting with the suspected scammer. Do not make an additional payment or enter an OTP, PIN or password.",
   "Contact the bank using an independently obtained channel. Ask about blocking affected payment methods, securing your account and disputing the transaction.",
   "Keep the transaction reference, amount, date, relevant messages and complaint number privately. Do not post them publicly.",
   "Follow the bank's instructions for a formal dispute; suspected fraud can also be reported to Nepal Police Cyber Bureau.",
   "If the regulated provider has not resolved your complaint, review Nepal Rastra Bank's grievance process. Refunds or recovery are not guaranteed."
  ],"links":["nrb","police","police_contact"]},
 "esewa": {
  "title":"eSewa wallet incident","group":"Money & payment","icon":"eS",
  "summary":"An unknown wallet payment, account takeover or fake merchant.",
  "urgent":"Stop further payments and contact official eSewa support promptly. Only eSewa or the relevant financial provider can restrict its own services.",
  "steps":[
   "Use the official eSewa app or website and the support contacts below. Do not call a number sent by a suspected scammer.",
   "Ask support to protect your account and guide you through the relevant dispute process. If linked bank details may be affected, contact the bank too.",
   "Keep transaction IDs and messages privately. Never send passwords, MPINs or OTPs to another person.",
   "Report the incident through eSewa's official process and follow its instructions. Report suspected cybercrime to police.",
   "If the provider's complaint process does not resolve the issue, consult the NRB grievance portal."
  ],"links":["esewa","esewa_fraud","nrb","police"]},
 "khalti": {
  "title":"Khalti wallet incident","group":"Money & payment","icon":"K",
  "summary":"Unauthorized wallet activity or a demand for a verification fee.",
  "urgent":"Do not approve another request. Contact Khalti support through its official contact page, and your bank if linked funds may be affected.",
  "steps":[
   "Open the official app or website yourself and contact customer support. Explain the unauthorized or suspicious transaction.",
   "Request steps to protect the account and affected payment methods. Do not follow any unsolicited remote-access or code-sharing instructions.",
   "Record transaction references, dates, complaint numbers and messages privately. Do not share PINs or OTPs.",
   "Follow Khalti's dispute instructions. Report suspected cybercrime through the Cyber Bureau's official route.",
   "For unresolved complaints after contacting the provider, review the Nepal Rastra Bank grievance portal."
  ],"links":["khalti","nrb","police"]},
 "sim": {
  "title":"Lost SIM or suspected SIM fraud","group":"Device & identity","icon":"SIM",
  "summary":"Sudden loss of service, missing SIM or unexpected number changes.",
  "urgent":"Contact your carrier using another trusted device and ask it to check and restrict the affected SIM if needed.",
  "steps":[
   "Check whether the loss of service is due to a known outage, but act promptly if there are unexpected account changes or a lost device.",
   "Contact Nepal Telecom or Ncell directly. Ask about blocking the SIM, verifying ownership and obtaining a replacement through an authorized service center.",
   "If verification codes or financial services may be affected, contact your bank and wallet providers through official channels.",
   "From a safe device, secure linked email and social accounts; review sign-in activity and recovery methods.",
   "Preserve notices or suspicious messages privately; report suspected fraud through the official police process."
  ],"links":["ntc","ncell","police"]},
 "identity": {
  "title":"Identity impersonation","group":"Device & identity","icon":"ID",
  "summary":"Someone is posing as you or using your identity without consent.",
  "urgent":"Warn affected contacts through a trusted channel. Never pay an impersonator or retaliate against a suspected account.",
  "steps":[
   "Keep screenshots, profile identifiers and relevant messages privately. Do not publish the alleged impersonator's personal details.",
   "Use the affected platform's official impersonation or hacked-account reporting flow.",
   "Secure the email and social accounts you control and review recovery settings and multi-factor authentication.",
   "If a financial account or identity document may be misused, contact the relevant institution through official channels.",
   "Consult Nepal Police Cyber Bureau's reporting instructions and use the appropriate form. Keep a copy of the complaint."
  ],"links":["meta","google","police","police_contact"]},
 "shopping": {
  "title":"Online shopping fraud","group":"Money & payment","icon":"SHOP",
  "summary":"Fake store, non-delivery, advance payment or fraudulent refund.",
  "urgent":"Do not send more money or pay a supposed refund processing fee. Contact your payment provider directly if fraud is suspected.",
  "steps":[
   "Preserve order details, payment evidence, the listing URL and messages privately. Do not share personal details publicly.",
   "Check the platform's official order or dispute process and report the seller or listing through that channel.",
   "Contact your bank or wallet provider promptly about any unauthorized or suspected fraudulent payment.",
   "Be cautious of follow-up requests for OTPs, account details or fees. A public CYVORA passport is not a guarantee of an honest transaction.",
   "Report suspected cybercrime through the Cyber Bureau; for unresolved regulated financial complaints, consult the NRB grievance portal."
  ],"links":["police","nrb"]},
}
REPORT_CATEGORIES={
 "phishing":"Phishing & suspicious links","payment":"Banking & wallet fraud","fake_job":"Fake jobs & recruitment",
 "fake_scholarship":"Fake scholarship & education offers","fake_shop":"Online shopping fraud","impersonation":"Impersonation & account misuse",
 "sim":"SIM-related fraud","other":"Other suspected online fraud",
}
SCENARIOS=[
 {"id":"scholarship","title":"Scholarship offer","message":"You have been selected for a fictional student grant. Pay a processing fee now or lose your place!","choices":["Pay immediately so the place is reserved.","Verify the grant through the institution’s independent official website before sending anything.","Share a screenshot of your ID in the group chat."],"answer":1,"explanation":"Unsolicited awards, urgent deadlines and upfront fees are warning signs. Verify the institution and its published application process independently."},
 {"id":"job","title":"Job advertisement","message":"A recruiter offers a high-paying work-from-home job and asks you to buy a starter package before the interview.","choices":["Verify the employer and role independently; do not pay for an unverified offer.","Pay the package fee to prove commitment.","Send your online banking password to the recruiter."],"answer":0,"explanation":"Upfront fees and unrealistic promises can indicate recruitment fraud. Real recruitment can be verified without sharing banking credentials."},
 {"id":"shopping","title":"Online shopping bargain","message":"An unknown seller offers an expensive phone at a huge discount if you pay an advance outside the shopping platform.","choices":["Use the seller's personal payment link.","Send the advance because the sale is ending.","Check the seller and use a platform's protected checkout or an independently verified arrangement."],"answer":2,"explanation":"Pressure to leave protected payment channels and unusually low prices are warning signals. Confirm the seller and dispute protections."},
 {"id":"otp","title":"Wallet verification request","message":"A fictional wallet support agent says your refund requires the six-digit code just sent to your phone.","choices":["Read the code aloud to finish the refund.","Do not share the code; contact support through the official wallet app.","Send the code with your PIN."],"answer":1,"explanation":"A verification code can authorize access or transactions. A refund request should be verified through official support, not through an unsolicited caller."},
 {"id":"impersonation","title":"Urgent message from a friend","message":"A message from a familiar-looking account asks for money due to an emergency. They say not to call.","choices":["Contact the friend through a separate, previously known channel before deciding.","Transfer the money without checking.","Share your wallet login so the friend can withdraw cash."],"answer":0,"explanation":"An account can be compromised or impersonated. Contact the person independently; urgency and secrecy should not replace verification."},
 {"id":"sim","title":"SIM security warning","message":"Someone claiming to represent a carrier asks you to install an unfamiliar screen-sharing app to prevent your SIM from being blocked.","choices":["Install the app and follow their directions.","Send your mobile account password to the caller.","End the call and contact the carrier through its official customer service channel."],"answer":2,"explanation":"Unsolicited screen sharing may expose accounts and codes. Verify carrier requests independently and avoid granting remote access."},
]
