# Harborlight Hotel Group - Guest Technology and Building Systems Handbook

**Document ID:** HLG-ITS-TEC-001  
**Version:** 1.0  
**Effective date:** 27 November 2026  
**Owner:** Head of Technical Services  
**Classification:** Internal operations - fictional company training material  
**Topic:** Technical

## Page 1 of 5 - Support architecture and incident control

### Service scope and accountability

Harborlight Technical Services supports guest wireless connectivity, in-room televisions, electronic room access, and the interfaces between occupied rooms and building systems. IT Support owns network infrastructure and entertainment connectivity. Engineering owns cooling equipment, electrical faults, and physical building defects. Security owns access authorization and emergency room-entry coordination. Reception remains the guest contact while these teams work together. The company, systems, targets, and policies described in this training handbook are fictional.

The Technical Service Console holds the authoritative incident record. Each incident includes the property, affected room or zone, equipment identifier, symptom, onset time, business impact, assigned technician, next update time, and any related outage. Network access points, television receivers, lock controllers, and room-control devices must have inventory references that resolve to their installation location and responsible team. A technician records the actual asset inspected rather than assuming a room number uniquely identifies the failed component.

### Priority and routing

An occupied-room incident receives acknowledgment within five minutes and technical assignment within ten minutes. Loss of room access, an unusable overnight room, or an outage affecting multiple occupied rooms requires immediate duty-manager notification. A guest unable to work because connectivity is unavailable receives priority assessment based on the required task and available alternatives. The target for an initial diagnosis is fifteen minutes after assignment; this is a diagnosis target rather than a promise that every fault can be repaired within that interval.

Technical incidents are routed by the failed component and its physical effects. An air-conditioning controller that displays an error can require Engineering even when it has a network connection. Repeated room-lock failures require Security involvement even if the lock uses software. Sound transmission through walls belongs to Engineering, while amplified equipment noise may also involve IT. The receiving team explicitly accepts each transfer, and the original owner retains coordination until acceptance is recorded.

### Diagnostics and change control

Technicians record the initial condition before resetting equipment. Useful evidence includes observed error codes, status indicators, affected services, device uptime, and recent configuration changes. Diagnostic access uses approved staff accounts and records the time and purpose of access. Guest passwords, personal streaming credentials, and authentication codes must not be collected in ticket notes. A guest may demonstrate a failure without surrendering control of a personal device.

A restart of shared infrastructure requires an impact assessment and approval by the on-duty technical lead. The assessment identifies connected rooms, active service dependencies, expected interruption, rollback steps, and the person communicating with reception. Changes affecting access control require Security approval as well. Individual-room troubleshooting must not expand into a floor-wide outage because a technician restarts the first shared device that appears relevant.

### Verification and closure

An incident is resolved only after the affected guest function succeeds under representative conditions. An access point appearing online does not prove that a guest can reach the internet. A television showing a menu does not prove streaming connectivity. A room controller displaying a setpoint does not prove cooling performance. The closure record includes the functional test, result, observation interval, technician, and remaining limitations. Guest contact attempts are recorded separately from technical verification.

<div style="page-break-after: always;"></div>

## Page 2 of 5 - Wireless connectivity and work continuity

### Network service design

Guest wireless service uses a dedicated network separated from staff administration, payment systems, and building controls. Access points connect to managed switches through identified ports, with room and corridor coverage recorded in the property network inventory. Guest authentication is associated with the reservation through the approved access portal. IT maintains the expected portal behavior, supported session duration, and service capacity for each property rather than assuming identical coverage across all floors.

Wireless acceptance checks include association with the guest network, address assignment, gateway reachability, name resolution, portal completion, and access to an approved external test page. A technician records the stage at which connectivity fails. Strong signal alone does not establish usable internet access, because a device can remain associated while address allocation, portal authorization, or upstream connectivity fails. Testing must distinguish a single-device condition from an access-point, floor, or property outage.

### Room-level troubleshooting

For a room with no usable Wi-Fi, the technician checks whether another approved test device can connect from the same location. The technician then compares room coverage with the corridor and an adjacent authorized test location. Signal quality, retransmissions, channel utilization, access-point client count, and recent disconnects help identify weak coverage or congestion. Diagnostic results are recorded without publishing another guest's device identifiers in the incident description.

If the device joins the network but cannot complete authentication, IT checks reservation eligibility, session expiry, duplicate-session handling, and portal availability. If authentication succeeds but internet access fails, IT checks address allocation, name resolution, gateway routing, and upstream service status in sequence. Clearing a guest session or restarting a room access point is performed only after its scope is understood. Repeated resets without a recorded hypothesis and result are not an acceptable diagnostic process.

### Work continuity and escalation

When a guest cannot work because room connectivity is unavailable, reception offers a verified alternative while IT investigates. Options include a tested business-center workstation, a quiet meeting space with confirmed connectivity, or a room move to an area with demonstrated service. A room move is offered only after the destination has been tested. Staff do not promise that a personal VPN or employer-managed application will work solely because an ordinary web page loads.

If multiple rooms share the same failure, the technical lead opens a parent outage and links affected-room incidents. The outage record identifies the affected access points, switch segment, authentication service, or upstream provider as evidence develops. Reception receives a common service-status update so that different shifts do not quote conflicting restoration times. Guests with urgent needs retain individual continuity tasks even while the underlying infrastructure fault is tracked centrally.

### Restoration and monitoring

After a connectivity repair, IT repeats authentication and external access from the affected room, confirms stable operation for at least ten minutes, and checks that neighboring devices remain connected. Capacity-related incidents require observation during a representative demand period rather than an empty-floor test alone. The record identifies the tested location and function, configuration changes, and any deferred coverage work. Recurrent room-specific dead zones enter the wireless improvement backlog with measured coverage evidence.

<div style="page-break-after: always;"></div>

## Page 3 of 5 - In-room television and entertainment connectivity

### Device configuration and dependencies

Each smart television is inventoried with its display identifier, receiver or hospitality-controller identifier, network connection type, firmware baseline, and room assignment. Managed televisions use the approved entertainment network and centrally maintained settings. The guest-facing configuration provides ordinary viewing controls while restricting administrative menus that can expose network credentials or disable the hospitality profile. A room reassignment or device replacement requires confirmation that the entertainment system points to the correct room profile.

Television connectivity depends on several distinct services: physical or wireless network access, address assignment, name resolution, correct device time, content entitlement, and provider availability. Casting introduces an additional room-association mechanism linking an authorized guest device to the intended display. IT documents which features each property supports. Staff must not advertise unrestricted casting or a particular streaming provider when those capabilities have not been enabled and tested at that property.

### Diagnostic sequence

For a television that cannot connect, the technician first distinguishes loss of picture, unavailable broadcast content, failed internet applications, and failed casting. The technician checks the input source, receiver status, cable connection, and approved diagnostic screen before changing settings. Where possible, the affected function is compared with a known-working room on the same service segment. This prevents an unnecessary television replacement when the actual fault is a shared entitlement or network service.

For application connectivity failures, IT verifies device time, address assignment, name resolution, gateway access, and provider status. A firmware update is applied only from the approved baseline and includes a rollback or replacement plan. Factory resets require the technical lead's approval because they can erase hospitality restrictions and room-association settings. After any reset, the device must be provisioned fully before it is returned to guest use.

### Casting and guest privacy

Casting authorization must associate the guest's active session with the intended television and expire according to the property configuration. Technicians verify the room code or pairing flow using a hotel test device. They must not test by connecting to an unrelated guest's display. When pairing behaves incorrectly, the room is removed from casting availability until the association can be verified, while other supported viewing functions remain available where feasible.

Guests enter streaming credentials themselves. Staff do not photograph login screens, request passwords, or store account tokens in service tickets. At checkout and after a room move, the hospitality system must clear guest-specific sessions according to the approved reset workflow. A device replacement requires the same privacy checks as a normal checkout reset. The technician records successful session clearing without copying personal account information into the asset record.

### Functional acceptance

Television service is accepted after the technician verifies picture and sound, channel or content loading, remote-control behavior, and the originally affected network function. Casting is tested separately when enabled. A television replacement must be secured physically, assigned to the correct room profile, and checked for prior guest sessions. If a provider outage remains unresolved, reception receives a specific limitation and available alternatives rather than a generic statement that the television has been fixed.

<div style="page-break-after: always;"></div>

## Page 4 of 5 - Overnight cooling and room-control faults

### System ownership and assessment

Engineering owns air-conditioning performance, while IT assists with control-network and interface faults. The room inventory identifies the thermostat, fan-coil or terminal unit, associated building-management point, and isolation arrangements. Reception records whether the issue is complete loss of cooling, abnormal noise, intermittent operation, a display fault, or an inability to change the setpoint. The actual room condition and guest impact determine urgency; a responsive control panel does not establish that the room is comfortable.

An overnight cooling failure in an occupied room receives immediate duty-manager notification when it prevents rest or leaves no suitable accommodation. Engineering contacts the guest or attends within fifteen minutes where access is authorized. Any burning smell, smoke, water near electrical equipment, or other immediate hazard follows the property's emergency response process. Guest recovery proceeds alongside fault diagnosis, especially when a repair would require intrusive work during sleeping hours.

### Diagnostic and recovery sequence

The technician checks the displayed setpoint, operating mode, measured room condition, occupancy controls, window contacts, and relevant fault indicators. Engineering then examines power availability, fan operation, filter condition, condensate alarms, and the appropriate central-system status using authorized procedures. Refrigerant, electrical, and other specialist work is restricted to competent personnel. A controller reset is documented with its observed effect rather than treated as proof that a mechanical problem has disappeared.

If the room cannot be restored promptly, reception offers a verified alternative room or another practical arrangement accepted by the guest. The destination room's cooling is tested before transfer, and reception coordinates luggage movement and access credentials. Temporary equipment is used only when approved for the location and inspected for safe installation. A temporary device does not justify closing a fault that still requires permanent repair, and an ordinary fan must not be described as equivalent cooling capacity.

### Performance verification

Following a cooling repair, Engineering records the starting room condition, operating settings, observed response, and assessment against the property's commissioning criteria. The observation interval must be long enough to demonstrate sustained operation, with a minimum twenty-minute check for a restarted room unit. A falling displayed value alone is insufficient if the sensor is defective or the unit repeatedly trips. Intermittent faults require additional monitoring and a follow-up task owned by Engineering.

If a room remains unsuitable for occupancy, reception blocks it in the property-management system and Engineering links the repair order to that status. Returning the room to inventory requires confirmation of sustained cooling, acceptable noise, absence of leaks, and completion of any cleaning after the repair. The duty manager accepts the release, and reception verifies that outstanding guest relocation and financial tasks have been handled independently of the asset repair.

### Acoustic interfaces

Noise from fans, vibration, loose television mounts, or building-control equipment is assessed as a technical defect when an identifiable asset is involved. Sound transmitted through walls, doors, or service penetrations is routed to Engineering's acoustic investigation process. Technicians document the location, time, operating conditions, and reproducibility without assuming that neighboring guests caused the disturbance. Overnight guest recovery may require relocation even when permanent acoustic work must wait for daytime access.

<div style="page-break-after: always;"></div>

## Page 5 of 5 - Electronic room access and technical assurance

### Authorization and lock diagnostics

Room-key issuance requires identity and reservation verification under the reception access-control procedure. Staff verify the intended room, authorized occupants, and credential validity period before producing a replacement. A verbal room number is not sufficient authorization. Security handles cases where identity cannot be established, a credential may have been stolen, or the room-assignment information conflicts. Emergency entry uses the approved Security process and remains separate from routine technical troubleshooting.

When a keycard fails, reception distinguishes an expired credential, incorrect room assignment, failed encoding, damaged card, low lock battery, reader fault, and mechanical latch obstruction. The lock's observed indicator and the circumstances of failure are recorded. A known-good authorized service credential can help isolate the fault when used by approved personnel. Diagnostic lock-event access is limited to the purpose of resolving the incident and does not permit unrelated inspection of guest movement.

### Repeated access failure

A second failed guest access attempt during the same stay triggers an escorted assessment by Security or an authorized technician instead of another unsupported card replacement. Reception arranges assistance at the room so that the guest is not repeatedly required to return to the desk. A third failed attempt triggers duty-manager escalation and consideration of a verified room move. The case records each failed attempt and intervention so that recurrence is visible across shifts.

The technician checks card encoding, validity times, room assignment, reader condition, battery status, latch alignment, and the relevant lock controller. Replacement credentials are tested at the correct door with authorization, and any compromised or superseded credentials are invalidated through the approved process. Mechanical repair and emergency access are performed only by authorized staff. An accessible door must never be left unsecured as a convenience workaround for a failing lock.

### Return to service and problem management

Electronic access is accepted after successful authorized entry, correct latch engagement, and verification that the door secures properly when closed. A room move requires credentials for the new room and cancellation of access that is no longer authorized. Any temporary access arrangement has an expiry and named owner. The technical incident remains open if the guest can enter but the door cannot reliably secure, because availability and security are separate acceptance requirements.

The technical lead examines repeat faults by room, asset, firmware version, network segment, and shift. Recurrent resets, repeated key issuance, and recurring overnight cooling failures create problem records for permanent corrective action. Each problem has a cause hypothesis supported by evidence, an investigation owner, and a measurable acceptance criterion. Closing individual incidents does not close the associated problem until the underlying control or repair has been verified.

### Operational reporting

Weekly technical reporting measures acknowledgment time, time to a usable workaround, verified restoration time, recurrence, and rooms held out of service. Scheduled maintenance interruptions are reported separately from unplanned outages. A parent outage and its linked room incidents are identified consistently to avoid counting one infrastructure repair as multiple independent restorations. Deferred work remains visible with an owner and due date, even when an affected guest has checked out.

Technical closure records retain diagnostic findings, approved changes, rollback outcomes, functional acceptance results, and guest follow-up tasks. A completed technician visit alone does not establish restoration. Operations samples closures to confirm that the original guest function was tested and that unresolved limitations were communicated accurately. These checks apply consistently to wireless access, television connectivity, cooling performance, and secure room entry.
