import uuid
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
import requests
import streamlit as st

st.set_page_config(page_title='STAT KKU | Room Booking', page_icon='📅', layout='wide')
TZ = ZoneInfo('Asia/Bangkok')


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
        st.error(str(e) if type(e) is ValueError else 'Backend returned an invalid response. Contact the administrator.')
    except Exception as e:
        st.error(f'Cannot reach the booking service: {type(e).__name__}: {e}')
    return None


def table(rows, columns):
    if rows:
        st.dataframe([{label: r.get(key, '') for key, label in columns} for r in rows],
                     hide_index=True, use_container_width=True)
    else:
        st.info('No reservations / ไม่มีรายการ')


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

snapshot = invoke('snapshot')
if snapshot is None:
    st.stop()
rooms = snapshot['rooms']
advisors = snapshot['advisors']
my = snapshot['mine']
assigned = snapshot['assigned']
is_teacher = snapshot['is_teacher']
with st.sidebar:
    st.caption('Instructor / อาจารย์' if is_teacher else 'Requester / ผู้ขอใช้ห้อง')
if 'flash' in st.session_state:
    st.success(st.session_state.pop('flash'))
if 'warning' in st.session_state:
    st.warning(st.session_state.pop('warning'))

c1,c2,c3 = st.columns(3)
c1.metric('Rooms / ห้อง', len(rooms))
c2.metric('My pending / รออนุมัติ', sum(r['status']=='Pending' for r in my))
c3.metric('My approved / อนุมัติแล้ว', sum(r['status']=='Approved' for r in my))
pages = ['Room schedule / ตารางห้อง','New booking / จองห้อง','My requests / รายการของฉัน']
if is_teacher:
    pages.append('Instructor approvals / อนุมัติคำขอ')
    if 'review' in st.query_params and 'page' not in st.session_state:
        st.session_state.page = pages[-1]
page = st.radio('Navigation', pages, horizontal=True, key='page', label_visibility='collapsed')

if page == pages[0]:
    st.subheader('Room availability / ตารางการใช้ห้อง')
    day = st.date_input('Date / วันที่', datetime.now(TZ).date())
    room_filter = st.selectbox('Room / ห้อง', ['All rooms'] + [r['room'] for r in rooms])
    rows = [r for r in snapshot['schedule'] if r['date']==day.isoformat() and (room_filter=='All rooms' or r['room']==room_filter)]
    table(rows, [('room','Room'),('start','Start'),('end','End'),('status','Status')])
    st.caption('Pending and approved requests reserve the selected time. Rejected requests release it.')
    st.subheader('Room capacities / ความจุห้อง')
    table(rooms, [('room','Room'),('capacity','Capacity')])

elif page == pages[1]:
    st.subheader('New reservation / ขอจองห้อง')
    if not rooms or not advisors:
        st.warning('Room or instructor directory is empty. Contact the administrator.')
        st.stop()
    room_map = {r['room']:r['capacity'] for r in rooms}
    room = st.selectbox('Room / ห้อง', list(room_map), format_func=lambda r:f'{r} — {room_map[r]} seats')
    if 'request_id' not in st.session_state:
        st.session_state.request_id = str(uuid.uuid4())
    with st.form('booking'):
        name = st.text_input('Name / ชื่อผู้จอง *', value=st.user.get('name',''), max_chars=150)
        st.caption(f'Email: {st.user.email}')
        a,b = st.columns(2)
        day = a.date_input('Date / วันที่ *', datetime.now(TZ).date(), min_value=datetime.now(TZ).date())
        people = b.number_input('Participants / จำนวนคน', min_value=1, max_value=room_map[room], value=1, step=1)
        a,b = st.columns(2)
        start = a.time_input('Start / เริ่ม *', time(9), step=900)
        end = b.time_input('End / สิ้นสุด *', time(10), step=900)
        purpose = st.text_input('Purpose / วัตถุประสงค์ *', max_chars=250)
        description = st.text_area('Description / รายละเอียด', max_chars=2000)
        advisor = st.selectbox('Instructor / Advisor / อาจารย์ที่ปรึกษา *', advisors)
        submit = st.form_submit_button('Submit request / ส่งคำขอ', type='primary')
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
                st.session_state.flash = f"Request {result['id']} recorded. Status: {result['status']}."
                if not result.get('email_sent'):
                    st.session_state.warning = 'Request saved, but notification was not confirmed. The instructor can still review it in the app; contact the department if needed.'
                st.rerun()

elif page == pages[2]:
    st.subheader('My requests / รายการของฉัน')
    table(my, [('date','Date'),('room','Room'),('start','Start'),('end','End'),('purpose','Purpose'),('advisor','Advisor'),('status','Status'),('notes','Notes'),('notification','Advisor email')])
    for r in my:
        if r['status']=='Pending' and r.get('id') and r.get('notification')!='Sent':
            if st.button(f"Retry advisor email: {r['room']} {r['date']} {r['start']}", key='retry'+r['id']):
                result=invoke('retry_email', id=r['id'])
                if result is not None:
                    st.session_state.flash = 'Notification sent.' if result['email_sent'] else 'Notification not confirmed; contact the department.'
                    st.rerun()

elif is_teacher and page == pages[-1]:
    st.subheader('Instructor approvals / การอนุมัติ')
    st.caption('Only requests assigned to your verified Google email are visible here.')
    focus = st.query_params.get('review','')
    pending = sorted([r for r in assigned if r['status']=='Pending'], key=lambda r:r['id']!=focus)
    if not pending:
        st.info('No pending requests / ไม่มีคำขอรออนุมัติ')
    for r in pending:
        if not r.get('id'):
            st.warning('An existing sheet entry has no app request ID. Ask the department administrator to review it.')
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
                    st.session_state.flash=f"Decision saved: {result['status']}"
                    if not result.get('email_sent'):
                        st.session_state.warning='Decision saved, but requester email was not confirmed.'
                    st.query_params.clear()
                    st.rerun()
    st.subheader('Decision history / ประวัติ')
    table([r for r in assigned if r['status']!='Pending'], [('date','Date'),('room','Room'),('start','Start'),('end','End'),('name','Requester'),('status','Status'),('notes','Notes')])
