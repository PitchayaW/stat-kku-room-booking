import uuid
import html
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
import requests
import streamlit as st

st.set_page_config(page_title='STAT KKU | Room Booking', page_icon='🗓️', layout='wide')
TZ = ZoneInfo('Asia/Bangkok')
CONTACT = 'หากพบปัญหา ติดต่อ พิชญา (pitcwi@kku.ac.th) / If you have problems, contact Pitchaya (pitcwi@kku.ac.th)'


def api(action, **data):
    config = st.secrets['backend']
    url = config['url']
    if urlparse(url).scheme != 'https' or urlparse(url).hostname != 'script.google.com':
        raise ValueError('Invalid backend URL.')
    response = requests.post(url, json={'secret': config['secret'], 'action': action,
                                       'actor': str(st.user.email).lower(), **data}, timeout=45)
    response.raise_for_status()
    result = response.json()
    if not result.get('ok'):
        raise ValueError(result.get('error', 'Request failed.'))
    return result['data']


def invoke(action, **data):
    try:
        return api(action, **data)
    except ValueError as e:
        msg = str(e) if type(e) is ValueError else 'Backend returned an invalid response. / ระบบตอบกลับผิดพลาด'
        if type(e) is not ValueError or 'administrator' in msg.lower():
            msg = msg.replace(' Contact the administrator.', '') + '\n\n' + CONTACT
        st.error(msg)
    except Exception:
        st.error('Cannot reach the booking service. Refresh or retry. / เชื่อมต่อระบบจองไม่ได้ กรุณาลองใหม่\n\n' + CONTACT)
    return None


def table(rows, columns):
    if rows:
        st.dataframe([{label: r.get(key, '') for key, label in columns} for r in rows],
                     hide_index=True, width='stretch')
    else:
        st.info('No reservations / ไม่มีรายการ')


DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
STATUS_LABEL = {
    'Pending': 'Waiting for instructor / รออาจารย์ที่ปรึกษาอนุมัติ',
    'Advisor Approved': 'Waiting for head of dept. / รอหัวหน้าสาขาอนุมัติ',
    'Approved': 'Approved, booking complete / อนุมัติแล้ว จองสำเร็จ',
    'Disapproved': 'Disapproved / ไม่อนุมัติ',
}
WAITING = ('Pending', 'Advisor Approved')


def labelled(rows):
    return [{**r, 'status': STATUS_LABEL.get(r['status'], r['status'])} for r in rows]
CAL_CSS = """<style>
.cal{display:grid;border:1px solid #d9dce1;border-radius:8px;font-size:12px;overflow-x:auto;background:#fff;color:#1f2937;color-scheme:light}
.cal .hd{background:#f4f5f7;color:#111827;font-weight:600;display:flex;align-items:center;justify-content:center;border-left:1px solid #e3e5e8;text-align:center;padding:0 4px}
.cal .tm{color:#6b7280;font-size:11px;text-align:right;padding-right:6px;border-top:1px solid #eceef1;transform:translateY(-1px)}
.cal .ln{border-left:1px solid #eceef1;border-top:1px solid #eceef1}
.cal .ev{margin:1px 3px;border-radius:4px;padding:2px 5px;overflow:hidden;line-height:1.25;z-index:1;color:#1f2937}
.cal .class{background:#e5e8ee;border-left:3px solid #64748b}
.cal .approved{background:#dcf3e4;border-left:3px solid #2f9e5a}
.cal .pending{background:#fff2d1;border-left:3px solid #d69a00}
.cal-legend span{display:inline-block;margin-right:14px;font-size:13px}
.cal-legend i{display:inline-block;width:11px;height:11px;border-radius:2px;margin-right:5px;vertical-align:-1px}
</style>"""


def to_min(t):
    h, m = map(int, str(t)[:5].split(':'))
    return h * 60 + m


def events_on(day_iso, schedule, classes, periods):
    """Regular classes (only inside teaching periods) plus pending/approved bookings for one date."""
    ev = []
    if any(p['from'] <= day_iso <= p['to'] for p in periods):
        dn = DAY_NAMES[date.fromisoformat(day_iso).weekday()]
        ev += [dict(room=c['room'], start=c['start'], end=c['end'], kind='class', label=c['course'])
               for c in classes if c['day'] == dn]
    ev += [dict(room=r['room'], start=r['start'], end=r['end'],
                kind='approved' if r['status'] == 'Approved' else 'pending',
                label={'Approved': 'Approved / อนุมัติแล้ว', 'Advisor Approved': 'Waiting for head / รอหัวหน้าสาขา'}
                .get(r['status'], 'Pending / รออนุมัติ'))
           for r in schedule if r['date'] == day_iso and r['status'] in ('Approved',) + WAITING]
    return ev


def render_calendar(columns, events):
    """columns: list of header labels; events: list of (column_index, event_dict)."""
    valid = [(i, e) for i, e in events if to_min(e['end']) > to_min(e['start'])]
    first = min([8 * 60] + [to_min(e['start']) // 60 * 60 for _, e in valid])
    last = max([18 * 60] + [-(-to_min(e['end']) // 60) * 60 for _, e in valid])
    slots = (last - first) // 15
    parts = [f'<div class="cal" style="grid-template-columns:52px repeat({len(columns)},minmax(110px,1fr));'
             f'grid-template-rows:34px repeat({slots},14px)">',
             '<div class="hd" style="grid-row:1;grid-column:1"></div>']
    for c, label in enumerate(columns):
        parts.append(f'<div class="hd" style="grid-row:1;grid-column:{c + 2}">{html.escape(label)}</div>')
    for h in range(first, last, 60):
        r = 2 + (h - first) // 15
        parts.append(f'<div class="tm" style="grid-row:{r}/span 4;grid-column:1">{h // 60:02d}:00</div>')
        for c in range(len(columns)):
            parts.append(f'<div class="ln" style="grid-row:{r}/span 4;grid-column:{c + 2}"></div>')
    for c in range(len(columns)):
        col_ev = sorted([e for i, e in valid if i == c], key=lambda e: (to_min(e['start']), -to_min(e['end'])))
        clusters, cur, cur_end = [], [], -1  # groups of events that overlap each other
        for e in col_ev:
            if cur and to_min(e['start']) >= cur_end:
                clusters.append(cur); cur = []
            cur.append(e); cur_end = max(cur_end, to_min(e['end'])) if len(cur) > 1 else to_min(e['end'])
        if cur:
            clusters.append(cur)
        for group in clusters:
            lanes = []  # end minute of the last event in each lane; overlapping events go side by side
            for e in group:
                k = next((j for j, end in enumerate(lanes) if end <= to_min(e['start'])), len(lanes))
                lanes[k:k + 1] = [to_min(e['end'])]
                e['_lane'], e['_n'] = k, None
            for e in group:
                e['_n'] = len(lanes)
        for e in col_ev:
            n = e['_n']
            r1 = 2 + (to_min(e['start']) - first) // 15
            r2 = max(r1 + 1, 2 + -(-(to_min(e['end']) - first) // 15))
            tip = html.escape(f"{e['start']}-{e['end']} {e['label']}")
            pos = f'width:calc({100 / n:.3f}% - 6px);margin-left:calc({100 * e["_lane"] / n:.3f}% + 3px);' if n > 1 else ''
            parts.append(f'<div class="ev {e["kind"]}" title="{tip}" style="grid-row:{r1}/{r2};grid-column:{c + 2};{pos}">'
                         f'<b>{e["start"]}-{e["end"]}</b><br>{html.escape(e["label"])}</div>')
    parts.append('</div>')
    legend = ('<div class="cal-legend" style="margin-top:8px"><span><i style="background:#e5e8ee;border:1px solid #64748b"></i>'
              'Class / มีเรียน</span><span><i style="background:#dcf3e4;border:1px solid #2f9e5a"></i>'
              'Approved / อนุมัติแล้ว</span><span><i style="background:#fff2d1;border:1px solid #d69a00"></i>'
              'Pending / รออนุมัติ</span></div>')
    # st.html renders the HTML directly (st.markdown may show it as plain text)
    st.html(CAL_CSS + ''.join(parts) + legend)


st.markdown('##### KHON KAEN UNIVERSITY · DEPARTMENT OF STATISTICS')
st.title('STAT | Room Booking')
st.caption('ระบบจองห้อง ภาควิชาสถิติ มหาวิทยาลัยขอนแก่น · All times in Asia/Bangkok (ICT)')
if not st.user.is_logged_in:
    st.info('Sign in with your Google account to view availability and submit requests.')
    st.button('Sign in with Google / เข้าสู่ระบบ', on_click=st.login, type='primary')
    st.stop()
if st.user.get('email_verified') is not True or not st.user.get('email'):
    st.error('A verified Google email address is required.')
    st.button('Sign out', on_click=st.logout)
    st.stop()

with st.sidebar:
    st.markdown('### STAT KKU')
    st.write(st.user.get('name', 'Google user'))
    st.caption(st.user.email)
    st.button('Sign out / ออกจากระบบ', on_click=st.logout)
    st.button('Refresh / โหลดใหม่')
    st.caption('ติดต่อผู้ดูแลระบบ / Contact: พิชญา [pitcwi@kku.ac.th](mailto:pitcwi@kku.ac.th)')

snapshot = invoke('snapshot')
if snapshot is None:
    st.stop()
rooms = snapshot['rooms']
advisors = snapshot['advisors']
my = snapshot['mine']
assigned = snapshot['assigned']
is_teacher = snapshot['is_teacher']
is_head = snapshot.get('is_head', False)
head_queue = snapshot.get('head_queue', [])
with st.sidebar:
    st.caption(' · '.join(([ 'Head of department / หัวหน้าสาขา'] if is_head else [])
                          + (['Instructor / อาจารย์'] if is_teacher else [])) or 'Requester / ผู้ขอใช้ห้อง')
if 'flash' in st.session_state:
    st.success(st.session_state.pop('flash'))
if 'warning' in st.session_state:
    st.warning(st.session_state.pop('warning'))

c1,c2,c3 = st.columns(3)
c1.metric('Rooms / ห้อง', len(rooms))
c2.metric('My pending / รออนุมัติ', sum(r['status'] in WAITING for r in my))
c3.metric('My approved / อนุมัติแล้ว', sum(r['status']=='Approved' for r in my))
pages = ['Room schedule / ตารางห้อง','New booking / จองห้อง','My requests / รายการของฉัน']
P_TEACH, P_HEAD = 'Instructor approvals / อาจารย์อนุมัติ', 'Head approvals / หัวหน้าสาขาอนุมัติ'
if is_teacher:
    pages.append(P_TEACH)
    if 'review' in st.query_params and 'page' not in st.session_state:
        st.session_state.page = P_TEACH
if is_head:
    pages.append(P_HEAD)
    if 'head_review' in st.query_params and 'page' not in st.session_state:
        st.session_state.page = P_HEAD
page = st.radio('Navigation', pages, horizontal=True, key='page', label_visibility='collapsed')

if page == pages[0]:
    st.subheader('Room calendar / ปฏิทินการใช้ห้อง')
    classes = snapshot.get('classes', [])
    periods = snapshot.get('periods', [])
    room_names = [r['room'] for r in rooms]
    view = st.radio('View', ['Day: all rooms / รายวัน ทุกห้อง', 'Week: one room / รายสัปดาห์ รายห้อง'],
                    horizontal=True, label_visibility='collapsed')
    if view.startswith('Day'):
        day = st.date_input('Date / วันที่', datetime.now(TZ).date())
        ev = events_on(day.isoformat(), snapshot['schedule'], classes, periods)
        render_calendar(room_names, [(room_names.index(e['room']), e) for e in ev if e['room'] in room_names])
    else:
        a, b = st.columns(2)
        room_sel = a.selectbox('Room / ห้อง', room_names)
        day = b.date_input('Week of / สัปดาห์ของวันที่', datetime.now(TZ).date())
        monday = day - timedelta(days=day.weekday())
        week = [monday + timedelta(days=k) for k in range(7)]
        ev = [(k, e) for k, dd in enumerate(week)
              for e in events_on(dd.isoformat(), snapshot['schedule'], classes, periods) if e['room'] == room_sel]
        render_calendar([f"{DAY_NAMES[k]} {dd:%d/%m}" for k, dd in enumerate(week)], ev)
    st.caption('Regular classes block the room during the semester (not in exam weeks). '
               'Requests waiting for approval and approved requests reserve the time; disapproved requests release it. '
               '/ ช่วงที่มีเรียนจองไม่ได้ ยกเว้นช่วงสอบและหลังสอบปลายภาค')
    with st.expander('Room capacities / ความจุห้อง'):
        table(rooms, [('room','Room'),('capacity','Capacity')])

elif page == pages[1]:
    st.subheader('New reservation / ขอจองห้อง')
    if not rooms or not advisors:
        st.warning('Room or instructor directory is empty. / ยังไม่มีข้อมูลห้องหรืออาจารย์\n\n' + CONTACT)
        st.stop()
    if 'booked' in st.session_state:
        b = st.session_state.booked
        st.success(f"ส่งคำขอจองสำเร็จ / Booking request submitted\n\n"
                   f"ขั้นตอน: อาจารย์ที่ปรึกษาอนุมัติ → หัวหน้าสาขาอนุมัติ → การจองเสร็จสมบูรณ์ (แจ้งทางอีเมล)  \n"
                   f"Steps: instructor approves → head of department approves → booking complete (you will be emailed)\n\n"
                   f"**ห้อง / Room:** {b['room']}  \n**วันที่ / Date:** {b['date']}  \n"
                   f"**เวลา / Time:** {b['start']}-{b['end']}  \n**วัตถุประสงค์ / Purpose:** {b['purpose']}  \n"
                   f"**อาจารย์ / Instructor:** {b['advisor']}  \n**สถานะ / Status:** {STATUS_LABEL.get(b['status'], b['status'])}")
        if b['email_sent']:
            st.info('ส่งอีเมลแจ้งอาจารย์แล้ว ติดตามสถานะได้ที่เมนู "My requests / รายการของฉัน" / The instructor has been emailed.')
        else:
            st.warning('บันทึกคำขอแล้ว แต่ยืนยันการส่งอีเมลถึงอาจารย์ไม่ได้ อาจารย์ยังเห็นคำขอในแอปได้ / Saved, but the email to the instructor was not confirmed.\n\n' + CONTACT)
        if st.button('จองห้องใหม่ / Make another booking', type='primary'):
            del st.session_state.booked
            st.session_state.pop('default_slot', None)
            st.rerun()
        st.stop()
    room_map = {r['room']:r['capacity'] for r in rooms}
    room = st.selectbox('Room / ห้อง', list(room_map), format_func=lambda r:f'{r} — {room_map[r]} seats')
    if 'request_id' not in st.session_state:
        st.session_state.request_id = str(uuid.uuid4())
    # Date and time sit outside the form so the page re-checks availability as soon as they change.
    a, b, c = st.columns(3)
    # Default: start 1 hour from now (rounded up to the next 15 minutes), lasting 1 hour.
    # If that would run past midnight, default to tomorrow 09:00-10:00.
    # Computed once per form, so the user's choice is not reset as the clock moves.
    now = datetime.now(TZ)
    if 'default_slot' not in st.session_state:
        t0 = now.replace(second=0, microsecond=0) + timedelta(hours=1)
        t0 += timedelta(minutes=-t0.minute % 15)
        t1 = t0 + timedelta(hours=1)
        if t1.date() != now.date() or t1.time() == time(0):
            t0 = datetime.combine(now.date() + timedelta(days=1), time(9), TZ)
            t1 = t0 + timedelta(hours=1)
        st.session_state.default_slot = (t0, t1)
    t0, t1 = st.session_state.default_slot
    day = a.date_input('Date / วันที่ *', t0.date(), min_value=now.date())
    start = b.time_input('Start / เริ่ม *', t0.time(), step=900)
    end = c.time_input('End / สิ้นสุด *', t1.time(), step=900)
    s_txt, e_txt = start.strftime('%H:%M'), end.strftime('%H:%M')
    busy = sorted([e for e in events_on(day.isoformat(), snapshot['schedule'], snapshot.get('classes', []),
                                        snapshot.get('periods', [])) if e['room'] == room],
                  key=lambda e: e['start'])
    clashes = [e for e in busy if s_txt < e['end'] and e['start'] < e_txt]
    time_ok = end > start and datetime.combine(day, start, TZ) > datetime.now(TZ)
    if not time_ok:
        st.error('เวลาไม่ถูกต้อง: ต้องเป็นเวลาในอนาคต และเวลาสิ้นสุดต้องหลังเวลาเริ่ม / Invalid time: must be in the future and end after start.')
    elif clashes:
        st.error('ห้องไม่ว่างในช่วงเวลานี้ / Room is not available at this time:\n\n' + '\n'.join(
            f"- {e['start']}-{e['end']} " + (f"มีเรียน: {e['label']}" if e['kind'] == 'class' else e['label'])
            for e in clashes))
    else:
        st.success(f'ห้อง {room} ว่าง {s_txt}-{e_txt} / Room is available.')
    if busy:
        st.caption(f'ช่วงที่ไม่ว่างของ {room} วันที่ {day:%d/%m/%Y} / Busy times: ' + ', '.join(
            f"{e['start']}-{e['end']}" + (' (class)' if e['kind'] == 'class' else '') for e in busy))
    else:
        st.caption(f'{room} ว่างทั้งวันในวันที่ {day:%d/%m/%Y} / Free all day.')
    with st.form('booking'):
        name = st.text_input('Name / ชื่อผู้จอง *', value=st.user.get('name',''), max_chars=150)
        st.caption(f'Email: {st.user.email}')
        people = st.number_input('Participants / จำนวนคน', min_value=1, max_value=room_map[room], value=1, step=1)
        purpose = st.text_input('Purpose / วัตถุประสงค์ *', max_chars=250)
        description = st.text_area('Description / รายละเอียด', max_chars=2000)
        advisor = st.selectbox('Instructor / Advisor / อาจารย์ที่ปรึกษา *', advisors)
        submit = st.form_submit_button('Submit request / ส่งคำขอ', type='primary', disabled=bool(clashes) or not time_ok)
    if submit:
        missing = [label for label, v in [('ชื่อผู้จอง / Name', name),
                                          ('วัตถุประสงค์ / Purpose', purpose)] if not v.strip()]
        if missing:
            st.error('กรุณากรอกข้อมูล / Please fill in: ' + ', '.join(missing))
        elif end <= start or datetime.combine(day, start, TZ) <= datetime.now(TZ):
            st.error('เวลาไม่ถูกต้อง: ต้องเป็นเวลาในอนาคต และเวลาสิ้นสุดต้องหลังเวลาเริ่ม / Invalid time: must be in the future and end after start.')
        else:
            result = invoke('create', id=st.session_state.request_id, room=room, date=day.isoformat(),
                            start=start.strftime('%H:%M'), end=end.strftime('%H:%M'), participants=int(people),
                            name=name.strip(), purpose=purpose.strip(), description=description.strip(), advisor=advisor)
            if result is not None:
                st.session_state.request_id = str(uuid.uuid4())
                st.session_state.booked = dict(room=room, date=f'{day:%d/%m/%Y}', start=s_txt, end=e_txt,
                                               purpose=purpose.strip(), advisor=advisor,
                                               status=result.get('status', 'Pending'),
                                               email_sent=bool(result.get('email_sent')))
                st.rerun()

elif page == pages[2]:
    st.subheader('My requests / รายการของฉัน')
    st.caption('ขั้นตอน: อาจารย์ที่ปรึกษาอนุมัติ → หัวหน้าสาขาอนุมัติ → จองสำเร็จ / Steps: instructor → head of department → complete')
    table(labelled(my), [('date','Date'),('room','Room'),('start','Start'),('end','End'),('purpose','Purpose'),('advisor','Advisor'),('status','Status'),('notes','Instructor notes'),('head_notes','Head notes')])
    for r in my:
        stuck = (r['status']=='Pending' and r.get('notification')!='Sent') or \
                (r['status']=='Advisor Approved' and r.get('head_notification')!='Sent')
        if r.get('id') and stuck:
            who = 'instructor / อาจารย์' if r['status']=='Pending' else 'head of department / หัวหน้าสาขา'
            if st.button(f"Resend email to {who}: {r['room']} {r['date']} {r['start']}", key='retry'+r['id']):
                result=invoke('retry_email', id=r['id'])
                if result is not None:
                    st.session_state.flash = 'Notification sent.' if result['email_sent'] else 'Notification not confirmed. / ยืนยันการส่งอีเมลไม่ได้ ' + CONTACT
                    st.rerun()

elif is_teacher and page == P_TEACH:
    st.subheader('Instructor approvals / อาจารย์ที่ปรึกษาอนุมัติ')
    st.caption('เมื่ออาจารย์อนุมัติ คำขอจะถูกส่งต่อให้หัวหน้าสาขาอนุมัติขั้นสุดท้าย / After you approve, the request goes to the head of department for final approval.')
    st.caption('Only requests assigned to your verified Google email are visible here.')
    focus = st.query_params.get('review','')
    pending = sorted([r for r in assigned if r['status']=='Pending'], key=lambda r:r['id']!=focus)
    if not pending:
        st.info('No pending requests / ไม่มีคำขอรออนุมัติ')
    for r in pending:
        if not r.get('id'):
            st.warning('An existing sheet entry has no app request ID, so it cannot be approved here. / รายการนี้ไม่มีรหัสคำขอ อนุมัติในแอปไม่ได้\n\n' + CONTACT)
            continue
        with st.expander(f"{r['room']} · {r['date']} · {r['start']}–{r['end']}", expanded=r['id']==focus or len(pending)==1):
            st.write('Requester:', r['name'], r['email'])
            st.write('Participants:', r['participants'])
            st.write('Purpose:', r['purpose'])
            st.write('Description:', r['description'])
            with st.form('review_'+r['id']):
                notes = st.text_area('Decision notes / หมายเหตุ', max_chars=1000)
                a,b=st.columns(2)
                approve=a.form_submit_button('Approve / อนุมัติ', type='primary')
                reject=b.form_submit_button('Disapprove / ไม่อนุมัติ')
            if approve or reject:
                result=invoke('decide', id=r['id'], decision='Approved' if approve else 'Disapproved', notes=notes)
                if result is not None:
                    st.session_state.flash=('อนุมัติแล้ว ส่งต่อให้หัวหน้าสาขา / Approved and forwarded to the head of department.'
                                            if result['status']=='Advisor Approved' else 'บันทึกผลแล้ว: ไม่อนุมัติ / Saved: disapproved.')
                    if not result.get('email_sent'):
                        st.session_state.warning=('Decision saved, but the email was not confirmed. / บันทึกแล้ว แต่ยืนยันการส่งอีเมลไม่ได้\n\n' + CONTACT)
                    st.query_params.clear()
                    st.rerun()
    st.subheader('Decision history / ประวัติ')
    table(labelled([r for r in assigned if r['status']!='Pending']), [('date','Date'),('room','Room'),('start','Start'),('end','End'),('name','Requester'),('status','Status'),('notes','Notes')])

elif is_head and page == P_HEAD:
    st.subheader('Head of department approvals / หัวหน้าสาขาอนุมัติ')
    st.caption('คำขอที่ผ่านการอนุมัติจากอาจารย์ที่ปรึกษาแล้ว การอนุมัติของหัวหน้าสาขาทำให้การจองเสร็จสมบูรณ์ และระบบจะแจ้งผู้จองทางอีเมล / '
               'Requests already approved by the instructor. Your approval completes the booking and emails the requester.')
    focus = st.query_params.get('head_review','')
    waiting = sorted([r for r in head_queue if r['status']=='Advisor Approved'], key=lambda r:r['id']!=focus)
    if not waiting:
        st.info('No requests waiting / ไม่มีคำขอรออนุมัติ')
    for r in waiting:
        with st.expander(f"{r['room']} · {r['date']} · {r['start']}–{r['end']} · {r['name']}", expanded=r['id']==focus or len(waiting)==1):
            st.write('Requester / ผู้จอง:', r['name'], r['email'])
            st.write('Participants / จำนวนคน:', r['participants'])
            st.write('Purpose / วัตถุประสงค์:', r['purpose'])
            st.write('Description / รายละเอียด:', r['description'])
            st.write('Instructor / อาจารย์ที่ปรึกษา:', r['advisor'], '(approved / อนุมัติแล้ว)')
            if r.get('notes'):
                st.write('Instructor notes / หมายเหตุอาจารย์:', r['notes'])
            with st.form('head_'+r['id']):
                notes = st.text_area('Decision notes / หมายเหตุ', max_chars=1000)
                a,b=st.columns(2)
                approve=a.form_submit_button('Approve / อนุมัติ', type='primary')
                reject=b.form_submit_button('Disapprove / ไม่อนุมัติ')
            if approve or reject:
                result=invoke('head_decide', id=r['id'], decision='Approved' if approve else 'Disapproved', notes=notes)
                if result is not None:
                    st.session_state.flash=('อนุมัติแล้ว การจองเสร็จสมบูรณ์ / Approved: booking complete.'
                                            if result['status']=='Approved' else 'บันทึกผลแล้ว: ไม่อนุมัติ / Saved: disapproved.')
                    if not result.get('email_sent'):
                        st.session_state.warning=('Decision saved, but the email to the requester was not confirmed. / บันทึกแล้ว แต่ยืนยันการส่งอีเมลถึงผู้จองไม่ได้\n\n' + CONTACT)
                    st.query_params.clear()
                    st.rerun()
    st.subheader('Decision history / ประวัติ')
    table(labelled([r for r in head_queue if r['status']!='Advisor Approved']), [('date','Date'),('room','Room'),('start','Start'),('end','End'),('name','Requester'),('advisor','Instructor'),('status','Status'),('head_notes','Notes')])
