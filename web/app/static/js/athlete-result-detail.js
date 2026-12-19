/* Athlete Result Detail: one athlete's mark at one meet, ranked.
 *
 * Loads the rankings for the mark and fills in the summary; the projections
 * and ranking cards are drawn by result-detail-common.js, loaded first. Values come from data- attributes on
 * #detail-root, not templated into the JavaScript.
 */
document.addEventListener('DOMContentLoaded', async () => {
  const detailRoot = document.getElementById('detail-root');
  const loadingState = document.getElementById('loading-state');
  const errorState = document.getElementById('error-state');
  const detailContent = document.getElementById('detail-content');
  const rankingsContainer = document.getElementById('rankings-container');
  const { buildTag } = ResultDetail;

  const athleteId = Number(detailRoot?.dataset?.athleteId);
  const meetId = Number(detailRoot?.dataset?.meetId);
  const eventName = detailRoot?.dataset?.eventName || '';
  const resultType = detailRoot?.dataset?.resultType || 'Final';

  ResultDetail.wireProjectionsToggle();

  if (!Number.isFinite(athleteId) || !Number.isFinite(meetId) || !eventName) {
    loadingState.classList.add('hidden');
    errorState.classList.remove('hidden');
    return;
  }

  try {
    const params = new URLSearchParams({ meet_id: meetId, event: eventName, result_type: resultType });
    const data = await TI.fetchJSON(`/api/athletes/${athleteId}/result-rankings?${params}`);
    if (!data || !data.rankings) throw new Error('Incomplete ranking payload');

    loadingState.classList.add('hidden');
    detailContent.classList.remove('hidden');

    const isRelay = data?.context?.event_type === 'Relay';
    renderSummary(data, isRelay);
    ResultDetail.renderProjections(data.where_do_i_rank, data.context, { highlightMeetId: meetId, isRelay });
    ResultDetail.renderRankings(rankingsContainer, data.rankings, data.context, [
      { key: 'overall', title: 'Overall Rank', description: 'See how your performance ranks among all participants for ' },
      { key: 'like_schools', title: 'Similar Enrollment Rank', description: 'See how your performance ranks among participants from schools of similar size to yours for' },
      { key: 'same_grade', title: 'Grade-Level Rank', description: 'See how your performance ranks among participants in your grade level for' },
    ], (key) => !(isRelay && key === 'same_grade'), { isRelay, showPlace: true });
  } catch (error) {
    loadingState.classList.add('hidden');
    errorState.classList.remove('hidden');
  }

  function renderSummary(data, isRelay) {
    const { context, target_result: target } = data;
    // The title is page_header's (the event); the year and the meet-level tag
    // lead the line under it.
    const title = detailContent.querySelector('header h1');
    if (title && context.event) title.textContent = context.event;
    const placeText = target.place ? `, ${TI.ordinal(target.place)} place` : '';
    document.getElementById('result-subtitle').innerHTML =
      `<span class="font-semibold tabular-nums">${TI.esc(context.year)}</span>${TI.meetTag(context.meet_type)}`
      + `<span>${TI.esc(`${target.result} in the ${String(context.result_type || '').toLowerCase()}${placeText}`)}</span>`;

    const tags = document.getElementById('result-tags');
    tags.innerHTML = '';
    tags.appendChild(buildTag(`Gender: ${context.gender || 'N/A'}`));
    if (target.school_name) tags.appendChild(buildTag(`School: ${target.school_name}`));
    if (target.enrollment) tags.appendChild(buildTag(`Enrollment: ${target.enrollment}`));
    if (isRelay && target.relay_team) tags.appendChild(buildTag(`Relay Team: ${target.relay_team.replace(/\s+,/g, ',')}`));
    if (target.meet_host) {
      tags.appendChild(buildTag(`Meet Host: ${target.meet_host}${target.meet_num ? ` (Meet ${target.meet_num})` : ''}`));
    }
  }
});
